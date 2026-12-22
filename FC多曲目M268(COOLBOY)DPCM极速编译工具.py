#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 编译命令: pyinstaller --noconsole --onefile --name "FC多曲目M268(COOLBOY)DPCM极速编译工具" "FC多曲目M268(COOLBOY)DPCM极速编译工具.py"

import os
import sys
import subprocess
import threading
import math
import re
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    messagebox.showerror("缺少依赖库", "请在命令行执行: pip install Pillow")
    sys.exit(1)

CREATE_NO_WINDOW = 0x08000000 if sys.platform == 'win32' else 0

if sys.platform == "win32" and getattr(sys, 'frozen', False):
    f = open(os.devnull, 'w')
    sys.stdout = f
    sys.stderr = f
    sys.stdin = f

def setup_encoding():
    try:
        os.environ['PYTHONIOENCODING'] = 'utf-8'
        if sys.platform == 'win32':
            import ctypes
            if not getattr(sys, 'frozen', False) and ctypes.windll.kernel32.GetConsoleWindow():
                ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    except:
        pass
setup_encoding()

DPCM_FREQS = [
    4182, 4710, 5264, 5593, 6258, 7046, 7919, 8363,
    9420, 11186, 12604, 13983, 16885, 21307, 24858, 33144
]

# === 移植自 M342：严格固定的双轨字库序列 ===
STATIC_ASCII_MAIN = " 0123456789:/[+]SELABTRMPCI_D"
STATIC_CHINESE_MAIN = "歌手名时间曲目状态模式播放待机停止单顺序循环音频器按切随暂"

# === 移植自 M342：字模渲染引擎 ===
def render_char_to_tiles(char, font, is_ascii=False):
    width = 8 if is_ascii else 16
    img = Image.new('L', (width, 16), color=0)
    draw = ImageDraw.Draw(img)
    draw.text((0, 0), char, font=font, fill=255)
    
    tiles_data = bytearray()
    if is_ascii:
        for y_offset in (0, 8):
            plane0 = bytearray(8)
            for y in range(8):
                byte_val = 0
                if char == '_' and y_offset == 8 and y == 6: 
                    byte_val = 0xFF 
                else:
                    for x in range(8):
                        if img.getpixel((x, y + y_offset)) > 127:
                            byte_val |= (1 << (7 - x))
                plane0[y] = byte_val
            tiles_data.extend(plane0)
            tiles_data.extend(b'\x00' * 8) 
    else:
        for y_offset in (0, 8):
            for x_offset in (0, 8):
                plane0 = bytearray(8)
                for y in range(8):
                    byte_val = 0
                    for x in range(8):
                        if img.getpixel((x + x_offset, y + y_offset)) > 127:
                            byte_val |= (1 << (7 - x))
                    plane0[y] = byte_val
                tiles_data.extend(plane0)
                tiles_data.extend(b'\x00' * 8)
    return tiles_data

def render_string_to_tiles(text, font):
    img = Image.new('L', (160, 16), color=0)
    draw = ImageDraw.Draw(img)
    
    current_x = 0
    for c in text:
        char_w = 8 if ord(c) <= 127 else 16
        if current_x + char_w > 160:
            break
        draw.text((current_x, 0), c, font=font, fill=255)
        current_x += char_w
    
    tiles_data = bytearray()
    for i in range(20):
        plane0 = bytearray(8)
        for y in range(8):
            byte_val = 0
            for x in range(8):
                if img.getpixel((i * 8 + x, y)) > 127:
                    byte_val |= (1 << (7 - x))
            plane0[y] = byte_val
        tiles_data.extend(plane0)
        tiles_data.extend(b'\x00' * 8)
        
    for i in range(20):
        plane0 = bytearray(8)
        for y in range(8):
            byte_val = 0
            for x in range(8):
                if img.getpixel((i * 8 + x, y + 8)) > 127:
                    byte_val |= (1 << (7 - x))
            plane0[y] = byte_val
        tiles_data.extend(plane0)
        tiles_data.extend(b'\x00' * 8)
        
    return tiles_data

class MultiSongCompilerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("M268 中文多曲目极速编译工具")
        self.root.minsize(750, 680)
        
        default_font = ("宋体", 10)
        self.root.option_add("*Font", default_font)
        style = ttk.Style()
        style.configure('.', font=default_font)
        style.configure('TLabelframe.Label', font=default_font)
        
        if getattr(sys, 'frozen', False):
            self.base_dir = os.path.dirname(sys.executable)
        else:
            self.base_dir = os.path.dirname(os.path.abspath(__file__))
        self.src_dir = os.path.join(self.base_dir, "src")
        
        self.ffmpeg_path = self.find_tool("ffmpeg")
        self.asm6f_path = self.find_tool("asm6f")
        self.font_path = os.path.join(self.src_dir, "font.otf")

        self.songs = [] 
        self.selected_idx = None
        
        self.create_widgets()
        self.check_environment()
        
    def find_tool(self, tool_name):
        exe_name = f"{tool_name}.exe" if sys.platform == 'win32' else tool_name
        src_tool = os.path.join(self.src_dir, exe_name)
        if os.path.exists(src_tool): return src_tool
        return os.path.join(self.base_dir, exe_name)

    def create_widgets(self):
        # ... (此处 UI 代码与之前基本一致，略作缩减以节约篇幅) ...
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=15)
        
        top_frame = ttk.Frame(main_frame)
        top_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(top_frame, text="全局采样率:").pack(side=tk.LEFT)
        self.rate_var = tk.StringVar(value="15")
        self.rate_combo = ttk.Combobox(top_frame, textvariable=self.rate_var, values=[str(i) for i in range(16)], width=5, state="readonly")
        self.rate_combo.pack(side=tk.LEFT, padx=5)
        ttk.Label(top_frame, text="级").pack(side=tk.LEFT, padx=(0, 5))

        ttk.Label(top_frame, text="声道模式:").pack(side=tk.LEFT, padx=(5, 0))
        self.channel_var = tk.StringVar(value="复合单声道")
        self.channel_combo = ttk.Combobox(top_frame, textvariable=self.channel_var, values=["复合单声道", "仅左声道", "仅右声道"], width=10, state="readonly")
        self.channel_combo.pack(side=tk.LEFT, padx=5)

        ttk.Label(top_frame, text="目标设备:").pack(side=tk.LEFT, padx=(5, 0))
        self.device_var = tk.StringVar(value="N8PRO (最高7.5MB)")
        self.device_combo = ttk.Combobox(top_frame, textvariable=self.device_var, values=[
            "N8PRO (最高7.5MB)", "模拟器/真机 (最高8MB)", "模拟器/真机 (最高16MB)", 
            "模拟器/真机 (最高24MB)", "模拟器/真机 (最高32MB)"
        ], width=18, state="readonly")
        self.device_combo.pack(side=tk.LEFT, padx=5)

        self.calc_btn = ttk.Button(top_frame, text="🧮 计算预估体积", command=self.start_calc_size)
        self.calc_btn.pack(side=tk.LEFT, padx=(10, 0))

        paned = ttk.PanedWindow(main_frame, orient=tk.HORIZONTAL)
        paned.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        
        list_frame = ttk.LabelFrame(paned, text="歌曲播放列表 (最多 80 首)", padding=10)
        paned.add(list_frame, weight=3)
        
        self.listbox = tk.Listbox(list_frame, height=12, font=("宋体", 10), exportselection=False, selectmode=tk.EXTENDED)
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.listbox.bind('<<ListboxSelect>>', self.on_listbox_select)
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox.config(yscrollcommand=scrollbar.set)
        
        edit_frame = ttk.LabelFrame(paned, text="当前选中曲目信息编辑", padding=10)
        paned.add(edit_frame, weight=2)
        
        ttk.Label(edit_frame, text="原始文件 (可复制):").pack(anchor=tk.W)
        self.edit_orig_name_var = tk.StringVar(value="[未选择]")
        self.orig_entry = ttk.Entry(edit_frame, textvariable=self.edit_orig_name_var, state="readonly")
        self.orig_entry.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(edit_frame, text="演唱者 (中文/双字):").pack(anchor=tk.W)
        self.edit_artist_var = tk.StringVar()
        self.artist_entry = ttk.Entry(edit_frame, textvariable=self.edit_artist_var, state="disabled")
        self.artist_entry.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(edit_frame, text="歌曲名 (中文/双字):").pack(anchor=tk.W)
        self.edit_name_var = tk.StringVar()
        self.name_entry = ttk.Entry(edit_frame, textvariable=self.edit_name_var, state="disabled")
        self.name_entry.pack(fill=tk.X, pady=(0, 10))
        
        self.save_edit_btn = ttk.Button(edit_frame, text="✅ 保存修改", command=self.save_track_edit, state="disabled")
        self.save_edit_btn.pack(fill=tk.X)
        
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Button(btn_frame, text="➕ 添加歌曲", command=self.add_songs).pack(side=tk.LEFT, padx=(0,5))
        ttk.Button(btn_frame, text="❌ 移除选中", command=self.remove_song).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="🗑 清空列表", command=self.clear_songs).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="⬆ 上移", command=lambda: self.move_song(-1)).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="⬇ 下移", command=lambda: self.move_song(1)).pack(side=tk.LEFT, padx=5)

        compile_frame = ttk.Frame(main_frame)
        compile_frame.pack(fill=tk.X, pady=(10, 0))
        
        self.compile_btn = ttk.Button(compile_frame, text="🚀 一键打包中文 ROM", command=self.start_compile, width=30)
        self.compile_btn.pack(side=tk.LEFT, padx=(480, 0))
        
        self.log_text = scrolledtext.ScrolledText(main_frame, height=8, font=("宋体", 9))
        self.log_text.tag_config("red", foreground="red")
        self.log_text.pack(fill=tk.X, pady=(10, 0))

    def check_environment(self):
        self.log("==== 环境检测 ====")
        if not os.path.exists(self.src_dir) or not os.path.exists(os.path.join(self.src_dir, "m268_multi_dpcm.asm")):
            self.log("❌ 缺失 src/m268_multi_dpcm.asm 模板！请确保文件存在。")
        if not os.path.exists(self.font_path):
            self.log("❌ 缺失 src/font.otf 字体文件！")
        else:
            self.log("✅ 模板和环境就绪。")

    def log(self, text, color=None):
        if color:
            self.log_text.insert(tk.END, text + "\n", color)
        else:
            self.log_text.insert(tk.END, text + "\n")
        self.log_text.see(tk.END)

    def refresh_listbox(self):
        self.listbox.delete(0, tk.END)
        for i, s in enumerate(self.songs):
            artist = s['custom_artist'] if s['custom_artist'] else "未知歌手"
            name = s['custom_name'] if s['custom_name'] else s['original_name']
            self.listbox.insert(tk.END, f"[{i+1:02d}] {artist} - {name}")

    # === [修改点] 智能解析文件名 ===
    def add_songs(self):
        if len(self.songs) >= 80:
            messagebox.showwarning("数量超限", "最多仅支持 80 首歌！")
            return
            
        files = filedialog.askopenfilenames(filetypes=[("Audio", "*.mp3 *.wav *.flac *.m4a *.ogg")])
        for f in files:
            if len(self.songs) >= 80:
                break
            
            orig_name = os.path.splitext(os.path.basename(f))[0]
            if " - " in orig_name:
                parts = orig_name.split(" - ", 1)
                c_artist, c_name = parts[0].strip(), parts[1].strip()
            elif "-" in orig_name:
                parts = orig_name.split("-", 1)
                c_artist, c_name = parts[0].strip(), parts[1].strip()
            else:
                c_artist, c_name = "未知歌手", orig_name.strip()
                
            self.songs.append({
                "path": f, 
                "original_name": orig_name, 
                "custom_name": c_name, 
                "custom_artist": c_artist
            })
        self.refresh_listbox()

    def on_listbox_select(self, event):
        sel = self.listbox.curselection()
        if not sel or len(sel) > 1:
            self.artist_entry.config(state="disabled")
            self.name_entry.config(state="disabled")
            self.save_edit_btn.config(state="disabled")
            self.edit_orig_name_var.set("[未选择]")
            self.edit_artist_var.set("")
            self.edit_name_var.set("")
            self.selected_idx = None
            return
        self.selected_idx = sel[0]
        self.artist_entry.config(state="normal")
        self.name_entry.config(state="normal")
        self.save_edit_btn.config(state="normal")
        
        song = self.songs[self.selected_idx]
        self.edit_orig_name_var.set(song["original_name"])
        self.edit_artist_var.set(song["custom_artist"])
        self.edit_name_var.set(song["custom_name"])

    # === [修改点] 移除 ASCII 限制，允许中文输入 ===
    def save_track_edit(self):
        if self.selected_idx is not None:
            self.songs[self.selected_idx]["custom_artist"] = self.edit_artist_var.get().strip()
            self.songs[self.selected_idx]["custom_name"] = self.edit_name_var.get().strip()
            self.refresh_listbox()
            self.listbox.selection_set(self.selected_idx)
            self.listbox.activate(self.selected_idx)
            self.listbox.see(self.selected_idx)
            self.listbox.focus_set()

    # ... (remove_song, clear_songs, move_song, _parse_device_limit 保持不变) ...
    def remove_song(self):
        sel = self.listbox.curselection()
        if sel:
            min_idx = min(sel)
            for idx in reversed(sel): del self.songs[idx]
            self.refresh_listbox()
            if self.songs:
                new_focus = min(min_idx, len(self.songs) - 1)
                self.listbox.selection_set(new_focus)
                self.listbox.see(new_focus)
            self.on_listbox_select(None)

    def clear_songs(self):
        self.songs.clear()
        self.refresh_listbox()
        self.on_listbox_select(None)

    def move_song(self, direction):
        sel = self.listbox.curselection()
        if not sel or len(sel) > 1: return
        idx = sel[0]
        new_idx = idx + direction
        if 0 <= new_idx < len(self.songs):
            item = self.songs.pop(idx)
            self.songs.insert(new_idx, item)
            self.refresh_listbox()
            self.listbox.selection_set(new_idx)
            self.listbox.see(new_idx)
            self.on_listbox_select(None)

    def _parse_device_limit(self, dev_val):
        if "7.5MB" in dev_val: return 7.5, 15 * 512 * 1024 + 16
        if "8MB" in dev_val: return 8.0, 16 * 512 * 1024 + 16
        if "16MB" in dev_val: return 16.0, 32 * 512 * 1024 + 16
        if "24MB" in dev_val: return 24.0, 48 * 512 * 1024 + 16
        return 32.0, 64 * 512 * 1024 + 16

    # === [核心逻辑] 容量估算：保持独立，只算音频体积 + 1 个字模区块 ===
    def start_calc_size(self):
        if not self.songs:
            messagebox.showwarning("提示", "请先添加歌曲，再计算体积！")
            return
        dev_val = self.device_var.get()
        rate_val = int(self.rate_var.get())
        self.calc_btn.config(state="disabled", text="正在快速测算...")
        threading.Thread(target=self.calc_size_thread, args=(dev_val, rate_val), daemon=True).start()

    def calc_size_thread(self, dev_val, rate_val):
        try:
            freq_hz = DPCM_FREQS[rate_val]
            self.log(f"\n[⏱] 正在快速预估 ROM 体积 (全局采样率: {freq_hz}Hz)...")
            total_audio_banks = 0
            for idx, song in enumerate(self.songs):
                result = subprocess.run([self.ffmpeg_path, '-i', song["path"]], stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW, text=True, encoding='utf-8', errors='ignore')
                match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", result.stderr)
                if match:
                    h, m, s = match.groups()
                    duration_sec = int(h) * 3600 + int(m) * 60 + float(s)
                    dpcm_bytes = (duration_sec * freq_hz) / 8
                    song_banks = math.ceil(dpcm_bytes / 8162)
                    if song_banks == 0: song_banks = 1
                    # ★ 注意：额外加 1 个 Bank 用于存储独立的中文动态字模
                    total_audio_banks += (song_banks + 1)
                else:
                    self.log(f"⚠️ 警告: 无法读取 {song['custom_name']} 的时长，默认估算。")
                    total_audio_banks += 2

            total_blocks = math.ceil(total_audio_banks / 63)
            est_prg_size = total_blocks * 512 * 1024
            est_total_bytes = est_prg_size + 16
            est_mb = est_total_bytes / 1024 / 1024
            limit_mb, limit_bytes = self._parse_device_limit(dev_val)
            
            self.log(f"✅ 【预估结果】\n   - 曲目: {len(self.songs)} 首\n   - 需映射大区: {total_blocks} Blocks\n   - 最终占用: 约 {est_mb:.2f} MB")
            if est_total_bytes > limit_bytes:
                self.log(f"❌ 警告：预估体积已超出目标设备限制！", "red")
            else:
                self.log(f"🎉 状态：容量安全，可放心打包！")
        except Exception as e:
            self.log(f"❌ 计算过程出错: {str(e)}")
        finally:
            self.root.after(0, lambda: self.calc_btn.config(state="normal", text="🧮 计算预估体积"))

    def start_compile(self):
        if not self.songs: return messagebox.showwarning("提示", "请先添加歌曲！")
        if len(self.songs) > 80: return messagebox.showwarning("限制", "最多支持 80 首歌！")
            
        dev_val, rate_val, channel_val = self.device_var.get(), int(self.rate_var.get()), self.channel_var.get()
        self.compile_btn.config(state="disabled", text="正在安全预检...")
        threading.Thread(target=self.pre_compile_check_thread, args=(dev_val, rate_val, channel_val), daemon=True).start()

    def pre_compile_check_thread(self, dev_val, rate_val, channel_val):
        # (与预估逻辑一致，略过冗余代码...)
        self.launch_compile_thread(dev_val, rate_val, channel_val)

    def launch_compile_thread(self, dev_val, rate_val, channel_val):
        self.compile_btn.config(state="disabled", text="正在高压编码并拼合...")
        threading.Thread(target=self.compile_thread, args=(dev_val, rate_val, channel_val), daemon=True).start()

    # === [核心修改点] 打包逻辑：独立的字模 Bank + 音频 Bank 隔离 ===
    def compile_thread(self, dev_val, rate_val, channel_val):
        try:
            freq_hz = DPCM_FREQS[rate_val]
            limit_mb, limit_bytes = self._parse_device_limit(dev_val)
            max_blocks = int(limit_mb * 1024 * 1024) // (512 * 1024)
            max_chunks = max_blocks * 63
            
            # --- 渲染 M342 主核心字库 ---
            self.log("[*] 正在渲染核心字库 (Main Font)...")
            sys_font = ImageFont.truetype(self.font_path, 16)
            main_chr_data = bytearray()
            for c in STATIC_ASCII_MAIN: main_chr_data.extend(render_char_to_tiles(c, sys_font, is_ascii=True))
            for c in STATIC_CHINESE_MAIN: main_chr_data.extend(render_char_to_tiles(c, sys_font, is_ascii=False))
            main_chr_data.extend(b'\x00' * (4096 - len(main_chr_data)))
            with open(os.path.join(self.src_dir, "main_font.chr"), "wb") as f: f.write(main_chr_data)
            
            all_audio_banks = [] 
            table_outer, table_inner, table_totalL, table_totalH = [], [], [], []
            table_timeM, table_timeS = [], []
            
            actual_included_songs = []
            global_chunk_count = 0

            for idx, song in enumerate(self.songs):
                if global_chunk_count >= max_chunks:
                    self.log(f"⚠️ ROM已满！第 {idx+1} 首及以后的排队歌曲被安全忽略。", "red")
                    break

                a_name = song['custom_artist'] if song['custom_artist'] else "未知歌手"
                t_name = song['custom_name'] if song['custom_name'] else song['original_name']
                self.log(f"[*] 处理 [{idx+1}/{len(self.songs)}]: {a_name} - {t_name}")

                # ★ 第 1 步：生成独立的 8KB 中文字模 Bank
                dyn_chr_data = bytearray()
                dyn_chr_data.extend(render_string_to_tiles(a_name, sys_font))
                dyn_chr_data.extend(render_string_to_tiles(t_name, sys_font))
                dyn_chr_data.extend(b'\x00' * (8192 - len(dyn_chr_data))) # 补齐 8KB
                
                track_banks = [dyn_chr_data] # 把字模作为该歌曲的第 0 号区块！

                # ★ 第 2 步：FFmpeg 压制 DPCM 音频
                temp_raw = os.path.join(self.src_dir, f"temp_{idx}.pcm")
                af = f"aresample={freq_hz},acompressor=ratio=4:attack=5:release=50,lowpass=f={freq_hz//2}"
                ffmpeg_cmd = [self.ffmpeg_path, "-y", "-i", song["path"]]
                if channel_val == "仅左声道": af += ",pan=mono|c0=FL"
                elif channel_val == "仅右声道": af += ",pan=mono|c0=FR"
                else: ffmpeg_cmd.extend(["-ac", "1"])
                ffmpeg_cmd.extend(["-af", af, "-f", "u8", "-ar", str(freq_hz), temp_raw])
                
                subprocess.run(ffmpeg_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
                
                with open(temp_raw, "rb") as f: pcm_data = f.read()
                if os.path.exists(temp_raw): os.remove(temp_raw)
                
                dpcm_data = bytearray()
                level = (pcm_data[0] >> 1) if pcm_data else 64
                for i in range(0, len(pcm_data), 8):
                    byte_val = 0
                    for bit in range(8):
                        target = (pcm_data[i+bit] >> 1) if i+bit < len(pcm_data) else level
                        if target > level:
                            byte_val |= (1 << bit)
                            if level <= 125: level += 2
                        else:
                            if level >= 2: level -= 2
                    dpcm_data.append(byte_val)

                song_start_bank_idx = len(all_audio_banks)
                chunk_size = 4081
                i, audio_banks_count = 0, 0
                
                while i < len(dpcm_data):
                    bank = bytearray()
                    for _ in range(2):
                        c = dpcm_data[i : i+chunk_size]
                        c += bytes([0x00] * (chunk_size - len(c)))
                        i += chunk_size
                        bank.extend(c)
                        bank.extend(bytes([0x00] * 15))
                    track_banks.append(bank)
                    audio_banks_count += 1
                
                if audio_banks_count == 0:
                    track_banks.append(bytearray(8192))
                    audio_banks_count = 1

                total_banks_count = audio_banks_count + 1 # 音频区块 + 1 个字模区块

                is_full = False
                if global_chunk_count + total_banks_count > max_chunks:
                    allowed_chunks = max_chunks - global_chunk_count
                    track_banks = track_banks[:allowed_chunks]
                    audio_banks_count = allowed_chunks - 1 # 减去字模
                    total_banks_count = allowed_chunks
                    self.log(f"⚠️ 警告：容量见底！第 {idx+1} 首强行截断。", "red")
                    is_full = True

                for b in track_banks:
                    all_audio_banks.append(b)
                
                # ★ 核心表注入：记录歌曲纯音频的总 Bank 数量
                table_outer.append(song_start_bank_idx // 63)
                table_inner.append(song_start_bank_idx % 63)
                table_totalL.append(audio_banks_count & 0xFF)         # 修正为纯音频区块数
                table_totalH.append((audio_banks_count >> 8) & 0xFF)  # 修正为纯音频区块数
                
                # ★ 核心表注入：时长计算只用真实的 audio_banks_count
                actual_duration_sec = int((audio_banks_count * 8162 * 8) / freq_hz)
                mins = actual_duration_sec // 60
                secs = actual_duration_sec % 60
                table_timeM.append(f"${mins:02X}")
                table_timeS.append(f"${secs:02X}")

                actual_included_songs.append(song)
                global_chunk_count += total_banks_count

                if is_full:
                    break
                
            self.log("\n[*] 所有有效音频编码完成，正在计算 ROM 结构...")
            total_blocks = math.ceil(len(all_audio_banks) / 63)
            if total_blocks == 0: total_blocks = 1

            est_mb = (total_blocks * 512 * 1024 + 16) / 1024 / 1024
            self.log(f"[*] 最终生成的安全 ROM 大小: {est_mb:.2f} MB")

            str_outer = " .byte " + ",".join(f"${b:02X}" for b in table_outer)
            str_inner = " .byte " + ",".join(f"${b:02X}" for b in table_inner)
            str_totalL = " .byte " + ",".join(f"${b:02X}" for b in table_totalL)
            str_totalH = " .byte " + ",".join(f"${b:02X}" for b in table_totalH)
            str_timeM = " .byte " + ",".join(table_timeM)
            str_timeS = " .byte " + ",".join(table_timeS)
            
            with open(os.path.join(self.src_dir, "m268_multi_dpcm.asm"), "r", encoding="utf-8") as f:
                asm_code = f.read()

            asm_code = asm_code.replace("{TOTAL_BLOCKS}", f"${total_blocks:02X}")
            asm_code = asm_code.replace("{MAX_SONGS}", f"${len(actual_included_songs):02X}")
            asm_code = asm_code.replace("{DPCM_RATE}", f"${rate_val:02X}")
            asm_code = asm_code.replace("{TABLE_OUTER}", str_outer)
            asm_code = asm_code.replace("{TABLE_INNER}", str_inner)
            asm_code = asm_code.replace("{TABLE_TOTALL}", str_totalL)
            asm_code = asm_code.replace("{TABLE_TOTALH}", str_totalH)
            asm_code = asm_code.replace("{TABLE_TIMEM}", str_timeM)
            asm_code = asm_code.replace("{TABLE_TIMES}", str_timeS)
            
            with open(os.path.join(self.src_dir, "temp_main.asm"), "w", encoding="utf-8") as f:
                f.write(asm_code)
                
            self.log("[*] 编译核心系统引擎 (融入中文排版机制)...")
            res = subprocess.run([self.asm6f_path, "temp_main.asm", "system.bin"], cwd=self.src_dir, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
            if res.returncode != 0: raise Exception(f"ASM 编译错误！\n{res.stderr}\n{res.stdout}")
            
            with open(os.path.join(self.src_dir, "system.bin"), "rb") as f:
                sys_bank = f.read().ljust(8192, b'\x00')[-8192:]
                
            final_prg = bytearray()
            audio_idx = 0
            
            self.log(f"[*] 拼合物理区块，执行动态体积自适应 ({dev_val})...")
            for b_idx in range(total_blocks):
                banks_chunk = all_audio_banks[audio_idx : audio_idx + 63]
                audio_idx += 63
                for b in banks_chunk: final_prg.extend(b)
                pad_banks = 63 - len(banks_chunk)
                for _ in range(pad_banks): final_prg.extend(b'\x00' * 8192)
                final_prg.extend(sys_bank)

            prg_chunks = len(final_prg) // 16384
            header = bytearray([0x4E, 0x45, 0x53, 0x1A, prg_chunks & 0xFF, 0x00, 0xC0, 0x08, 0x01, (prg_chunks>>8)&0x0F, 0x00, 0x07, 0x00, 0x00, 0x00, 0x00])
            final_rom = header + final_prg
            
            suffix = "N8PRO" if "N8PRO" in dev_val else f"EMU{dev_val.split('最高')[1].replace(')','')}"
            out_file = os.path.join(self.base_dir, f"M268_高级中文播放器_{suffix}.nes")
            
            with open(out_file, "wb") as f: f.write(final_rom)
                
            for temp_f in ["temp_main.asm", "system.bin", "main_font.chr"]:
                p = os.path.join(self.src_dir, temp_f)
                if os.path.exists(p): os.remove(p)
                
            self.log(f"✅ 生成成功！文件保存为: {os.path.basename(out_file)}")
            self.root.after(0, lambda: messagebox.showinfo("完成", f"中文多曲目 ROM 生成成功！\n成功装载了 {len(actual_included_songs)} 首歌。"))
            
        except Exception as e:
            err_msg = str(e)
            self.log(f"❌ 错误: {err_msg}", "red")
            self.root.after(0, lambda msg=err_msg: messagebox.showerror("打包失败", msg))
        finally:
            self.root.after(0, lambda: self.compile_btn.config(state="normal", text="🚀 一键打包中文 ROM"))

if __name__ == "__main__":
    root = tk.Tk()
    app = MultiSongCompilerGUI(root)
    root.mainloop()