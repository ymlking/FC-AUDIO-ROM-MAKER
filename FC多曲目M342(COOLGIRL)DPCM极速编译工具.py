#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 编译命令: pyinstaller --noconsole --onefile --name "FC多曲目M342(COOLGIRL)DPCM极速编译工具" "FC多曲目M342(COOLGIRL)DPCM极速编译工具.py"

import os
import sys
import subprocess
import threading
import math
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    messagebox.showerror("缺少依赖库", "请在命令行执行: pip install Pillow")
    sys.exit(1)

CREATE_NO_WINDOW = 0x08000000 if sys.platform == 'win32' else 0

DPCM_FREQS = [
    4182, 4710, 5264, 5593, 6258, 7046, 7919, 8363,
    9420, 11186, 12604, 13983, 16885, 21307, 24858, 33144
]

# 严格固定的双轨字库序列 (保证 PPU 不冲突)
STATIC_ASCII_MAIN = " 0123456789:/[+]SELABTRMPCI_D"
STATIC_CHINESE_MAIN = "歌手名时间曲目状态模式播放待机停止单顺序循环音频器按切随暂"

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
    
    # === [核心修复] 严格按照 8/16 像素步进逐字绘制，彻底防止字距粘连与半字截断 ===
    current_x = 0
    for c in text:
        # 判断字符宽度：ASCII 字符占 8px，中文字符占 16px
        char_w = 8 if ord(c) <= 127 else 16
        
        # 边界防呆检测：如果当前字符画上去会超出 160px 画布边缘，则直接截断丢弃
        if current_x + char_w > 160:
            break
            
        # 独立绘制单字，彻底避开 Pillow 默认的连字渲染排版
        draw.text((current_x, 0), c, font=font, fill=255)
        current_x += char_w
    # =========================================================================
    
    tiles_data = bytearray()
    
    # 转换上半部分 (前 20 个 Tile)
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
        
    # 转换下半部分 (后 20 个 Tile)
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

class NESDPCMAlbumCompilerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("FC多曲目M342 DPCM极速编译工具 - 手工排版稳定版")
        self.root.minsize(920, 680)
        
        self.style = ttk.Style()
        self.style.configure(".", font=("宋体", 10))
        self.style.configure("Title.TLabel", font=("宋体", 14, "bold"), foreground="#2c3e50")
        
        self.base_dir = os.path.dirname(os.path.abspath(__file__)) if not getattr(sys, 'frozen', False) else os.path.dirname(sys.executable)
        self.src_dir = os.path.join(self.base_dir, "src")
        
        self.ffmpeg_path = self.find_tool("ffmpeg")
        self.asm6f_path = self.find_tool("asm6f")
        self.font_path = os.path.join(self.src_dir, "font.otf")
        self.tracks = [] 
        
        self.create_widgets()
        self.check_env()

    def check_env(self):
        self.log_message("==== 环境自检 ====")
        try:
            res = subprocess.run([self.ffmpeg_path, "-version"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
            if res.returncode == 0:
                self.log_message("✅ FFmpeg 环境检测通过。")
            else:
                self.log_message("⚠️ FFmpeg 存在但运行异常！")
        except FileNotFoundError:
            self.log_message("❌ 错误：未找到 ffmpeg，请确保它已安装并加入系统 PATH！")
            
        if not os.path.exists(self.asm6f_path):
            self.log_message("❌ 错误：未找到 asm6f.exe")
        else:
            self.log_message("✅ ASM6f 环境检测通过。")
            
        if not os.path.exists(self.font_path):
            self.log_message("⚠️ 错误：未找到 src/font.otf，将无法渲染中文！")

    def find_tool(self, tool_name):
        exe_name = f"{tool_name}.exe" if sys.platform == 'win32' else tool_name
        for p in [os.path.join(self.src_dir, exe_name), os.path.join(self.base_dir, exe_name)]:
            if os.path.exists(p): return p
        return tool_name

    def get_audio_duration(self, file_path):
        try:
            cmd = [self.ffmpeg_path, "-i", file_path]
            res = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=CREATE_NO_WINDOW, text=True, encoding='utf-8', errors='ignore')
            import re
            match = re.search(r'Duration:\s*(\d+):(\d+):(\d+\.\d+)', res.stderr)
            if match:
                h, m, s = match.groups()
                return int(h) * 3600 + int(m) * 60 + float(s)
        except:
            pass
        return 0.0

    def create_widgets(self):
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=15)
        
        ttk.Label(main_frame, text="M342 DPCM 多曲目专辑打包器", style="Title.TLabel").pack(pady=(0, 15))
        
        list_outer_frame = ttk.LabelFrame(main_frame, text="播放列表 (最多 99 首)", padding="10")
        list_outer_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 10))
        
        left_list_frame = ttk.Frame(list_outer_frame)
        left_list_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        
        scrollbar = ttk.Scrollbar(left_list_frame, orient=tk.VERTICAL)
        self.track_listbox = tk.Listbox(left_list_frame, height=10, font=("宋体", 10), selectmode=tk.EXTENDED, exportselection=False, yscrollcommand=scrollbar.set)
        scrollbar.config(command=self.track_listbox.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.track_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.track_listbox.bind('<<ListboxSelect>>', self.on_track_select)
        
        btn_frame = ttk.Frame(list_outer_frame)
        btn_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(10, 10))
        for text, cmd in [("添加曲目...", self.add_track), ("移除选中", self.remove_track), ("上移", lambda: self.move_track(-1)), ("下移", lambda: self.move_track(1)), ("清空", self.clear_tracks)]:
            ttk.Button(btn_frame, text=text, command=cmd).pack(fill=tk.X, pady=2)

        edit_frame = ttk.LabelFrame(list_outer_frame, text="单曲信息编辑", padding="10")
        edit_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=False, ipadx=10)
        
        self.edit_orig_name_var, self.edit_custom_artist_var, self.edit_custom_name_var = tk.StringVar(value="[未选择]"), tk.StringVar(), tk.StringVar()
        ttk.Label(edit_frame, text="原始文件 (可复制):").pack(anchor=tk.W)
        ttk.Entry(edit_frame, textvariable=self.edit_orig_name_var, state="readonly", width=25).pack(fill=tk.X, pady=(0, 5))
        ttk.Label(edit_frame, text="歌手 (最多10字):").pack(anchor=tk.W)
        ttk.Entry(edit_frame, textvariable=self.edit_custom_artist_var, width=25).pack(fill=tk.X, pady=2)
        ttk.Label(edit_frame, text="歌名 (最多10字):").pack(anchor=tk.W)
        ttk.Entry(edit_frame, textvariable=self.edit_custom_name_var, width=25).pack(fill=tk.X, pady=2)
        ttk.Button(edit_frame, text="保存修改", command=self.save_track_edit).pack(pady=(10, 0))

        param_frame = ttk.LabelFrame(main_frame, text="全局 DPCM 编码参数", padding="10")
        param_frame.pack(fill=tk.X, pady=(0, 10))
        
        ttk.Label(param_frame, text="目标 Flash 容量:").pack(side=tk.LEFT)
        self.rom_size_var = tk.StringVar(value="32MB")
        size_cb = ttk.Combobox(param_frame, textvariable=self.rom_size_var, values=["8MB", "16MB", "32MB", "64MB", "96MB", "128MB"], width=8, state="readonly")
        size_cb.pack(side=tk.LEFT, padx=(5, 15))
        size_cb.bind("<<ComboboxSelected>>", lambda e: self.update_capacity_label())

        ttk.Label(param_frame, text="采样率等级:").pack(side=tk.LEFT)
        self.bitrate_var = tk.StringVar()
        self.rate_cb = ttk.Combobox(param_frame, textvariable=self.bitrate_var, values=[f"{i} ({freq} Hz)" for i, freq in enumerate(DPCM_FREQS)], width=14, state="readonly")
        self.rate_cb.current(15)
        self.rate_cb.pack(side=tk.LEFT, padx=(5, 15))
        self.rate_cb.bind("<<ComboboxSelected>>", lambda e: self.update_capacity_label())
        
        ttk.Label(param_frame, text="声道模式:").pack(side=tk.LEFT)
        self.channel_mode_var = tk.StringVar(value="复合单声道")
        self.channel_cb = ttk.Combobox(param_frame, textvariable=self.channel_mode_var, values=["复合单声道", "仅左声道", "仅右声道"], width=12, state="readonly")
        self.channel_cb.pack(side=tk.LEFT, padx=(5, 15))
        
        self.cap_label = ttk.Label(param_frame, text="估算占用: 0.00 MB / 0.00 MB (0.0%)", font=("Arial", 10, "bold"), foreground="blue")
        self.cap_label.pack(side=tk.RIGHT, padx=(10, 10))
        
        action_frame = ttk.Frame(main_frame)
        action_frame.pack(fill=tk.X, pady=(0, 5))
        
        self.align_rom_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(action_frame, text="强制对齐容量并填充静音 (实体卡必选)", variable=self.align_rom_var).pack(side=tk.LEFT)
        
        self.auto_clean_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(action_frame, text="清理临时文件", variable=self.auto_clean_var).pack(side=tk.LEFT, padx=(15, 0))
        
        self.compile_btn = ttk.Button(action_frame, text="🚀 一键编译生成 NES", command=self.start_compilation, width=22)
        self.compile_btn.pack(side=tk.RIGHT)
        
        log_frame = ttk.LabelFrame(main_frame, text="操作日志", padding="5")
        log_frame.pack(fill=tk.BOTH, expand=True)
        self.log_text = scrolledtext.ScrolledText(log_frame, wrap=tk.WORD, font=("宋体", 9), height=6)
        self.log_text.pack(fill=tk.BOTH, expand=True)
        
        self.update_capacity_label()

    def log_message(self, message):
        self.root.after(0, self._log_message_safe, message)

    def _log_message_safe(self, message):
        self.log_text.config(state='normal')
        self.log_text.insert(tk.END, message + "\n")
        self.log_text.see(tk.END)
        self.log_text.config(state='disabled')

    def refresh_listbox(self):
        self.track_listbox.delete(0, tk.END)
        for i, t in enumerate(self.tracks):
            has_custom = bool(t.get('custom_name') or t.get('custom_artist'))
            if has_custom:
                artist = t['custom_artist'] if t['custom_artist'] else "未知歌手"
                name = t['custom_name'] if t['custom_name'] else t['original_name']
                display_name = f"{artist} - {name}"
            else:
                display_name = t['original_name']
                
            # DPCM 脚本特有的 duration_sec 键名适配
            mm = int(t['duration_sec'] // 60)
            ss = int(t['duration_sec'] % 60)
            self.track_listbox.insert(tk.END, f"{i+1}. [{mm:02d}:{ss:02d}] {display_name}")
            
        # 必须保留这句，用于 DPCM 计算实时容量
        self.update_capacity_label()

    def on_track_select(self, event):
        sel = self.track_listbox.curselection()
        if len(sel) == 1:
            idx = sel[0]
            t = self.tracks[idx]
            self.edit_orig_name_var.set(t.get('original_name', ''))
            self.edit_custom_name_var.set(t.get('custom_name', ''))
            self.edit_custom_artist_var.set(t.get('custom_artist', ''))
        elif len(sel) > 1:
            self.edit_orig_name_var.set("[已选中多首曲目]")
            self.edit_custom_name_var.set("")
            self.edit_custom_artist_var.set("")
        else:
            self.edit_orig_name_var.set("[未选择曲目]")
            self.edit_custom_name_var.set("")
            self.edit_custom_artist_var.set("")
            
    def save_track_edit(self):
        sel = self.track_listbox.curselection()
        if len(sel) == 1:
            idx = sel[0]
            self.tracks[idx]['custom_name'] = self.edit_custom_name_var.get().strip()
            self.tracks[idx]['custom_artist'] = self.edit_custom_artist_var.get().strip()
            
            self.refresh_listbox()
            
            # === 移植 PCM 工具修复焦点丢失的“四重锁死” ===
            self.track_listbox.selection_set(idx)  # 1. 恢复蓝色高亮框
            self.track_listbox.activate(idx)       # 2. 将键盘虚线指针强行锚定到当前项（防方向键拐跑）
            self.track_listbox.see(idx)            # 3. 强制把滚动条拽下来，让该项处于可视窗口内
            self.track_listbox.focus_set()         # 4. 把操作系统的键盘响应权从“保存按钮”抢回给列表

    def add_track(self):
        if len(self.tracks) >= 99:
            messagebox.showwarning("限制", "最多支持 99 首！")
            return
        files = filedialog.askopenfilenames(title="选择音频文件", filetypes=[("音频", "*.mp3 *.wav *.flac *.m4a *.ogg")])
        for f in files:
            if len(self.tracks) < 99:
                norm_f = os.path.normpath(f)
                dur = self.get_audio_duration(norm_f)
                
                orig_name = os.path.splitext(os.path.basename(norm_f))[0]
                if " - " in orig_name:
                    parts = orig_name.split(" - ", 1)
                    c_artist, c_name = parts[0].strip(), parts[1].strip()
                elif "-" in orig_name:
                    parts = orig_name.split("-", 1)
                    c_artist, c_name = parts[0].strip(), parts[1].strip()
                else:
                    c_artist, c_name = "未知歌手", orig_name.strip()
                
                self.tracks.append({
                    'path': norm_f, 
                    'original_name': orig_name, 
                    'custom_name': c_name, 
                    'custom_artist': c_artist,
                    'duration_sec': dur
                })
        self.refresh_listbox()

    def remove_track(self):
        sel = self.track_listbox.curselection()
        if not sel: return
        
        # 1. 计算焦点的新位置 (记录最上面的选定项索引，作为删除后的基准)
        min_idx = min(sel)
        
        # 2. 从数据列表中删除
        for idx in sorted(sel, reverse=True): 
            self.tracks.pop(idx)
            
        # 3. 刷新界面
        self.refresh_listbox()
        
        # 4. 焦点逻辑：如果后面还有数据，指向原位置；否则指向最后一行
        if self.tracks:
            new_focus = min(min_idx, len(self.tracks) - 1)
            self.track_listbox.selection_set(new_focus)
            self.track_listbox.activate(new_focus) # 防虚线框乱跑
            self.track_listbox.see(new_focus)      # 确保滚动条跟随焦点
            
        # 5. 重置右侧编辑区残留
        self.edit_orig_name_var.set("[未选择]")
        self.edit_custom_name_var.set("")
        self.edit_custom_artist_var.set("")

    def move_track(self, direction):
        sel = self.track_listbox.curselection()
        if not sel: return
        indices = list(sel)
        new_sel = []
        if direction == -1:
            for idx in sorted(indices):
                if idx > 0 and (idx - 1) not in indices:
                    self.tracks[idx], self.tracks[idx - 1] = self.tracks[idx - 1], self.tracks[idx]
                    new_sel.append(idx - 1)
                else: new_sel.append(idx)
        else:
            for idx in sorted(indices, reverse=True):
                if idx < len(self.tracks) - 1 and (idx + 1) not in indices:
                    self.tracks[idx], self.tracks[idx + 1] = self.tracks[idx + 1], self.tracks[idx]
                    new_sel.append(idx + 1)
                else: new_sel.append(idx)
                
        self.refresh_listbox()
        
        # 恢复选中状态
        for idx in new_sel: 
            self.track_listbox.selection_set(idx)
            
        # 追加滚动条智能跟随
        if new_sel:
            self.track_listbox.see(new_sel[0])

    def clear_tracks(self):
        self.tracks.clear()
        self.refresh_listbox()

    def update_capacity_label(self):
        if not self.tracks:
            self.cap_label.config(text="估算占用: 0.00 MB / 0.00 MB (0.0%)", foreground="blue")
            return
            
        rate_idx = self.rate_cb.current()
        rate_hz = DPCM_FREQS[rate_idx]
        
        total_bytes_est = sum(t['duration_sec'] * (rate_hz / 8) + 8192 for t in self.tracks)
        
        mb_str = self.rom_size_var.get().replace("MB", "")
        max_bytes = int(mb_str) * 1024 * 1024
        
        max_superbanks = max_bytes // (512 * 1024)
        max_audio_chunks = (max_superbanks - 1) * 61
        effective_max = max_audio_chunks * 8192
        
        pct = (total_bytes_est / effective_max) * 100 if effective_max > 0 else 0
        cap_mb = total_bytes_est / (1024 * 1024)
        max_mb = effective_max / (1024 * 1024)
        
        color = "red" if pct > 100 else "green"
        self.cap_label.config(text=f"估算占用: {cap_mb:.2f} MB / {max_mb:.2f} MB ({pct:.1f}%)", foreground=color)

    def get_prg_header_bytes(self, prg_rom_len):
        chunks = prg_rom_len // 16384
        if chunks < 0xF00:
            return (chunks & 0xFF), ((chunks >> 8) & 0x0F), prg_rom_len
        else:
            for m in range(4):
                mm_val = m * 2 + 1
                if prg_rom_len % mm_val == 0:
                    base = prg_rom_len // mm_val
                    if (base & (base - 1)) == 0 and base > 0:
                        e = int(math.log2(base))
                        return ((e << 2) | m), 0x0F, prg_rom_len
            exp = 0
            valid_bytes = 1
            while valid_bytes < prg_rom_len:
                valid_bytes *= 2
                exp += 1
            return (exp << 2) | 0, 0x0F, valid_bytes

    def start_compilation(self):
        if not self.tracks: return messagebox.showerror("错误", "请至少添加一首曲目！")
        
        rate_idx = self.rate_cb.current()
        rate_hz = DPCM_FREQS[rate_idx]
        total_bytes_est = sum(t['duration_sec'] * (rate_hz / 8) + 8192 for t in self.tracks)
        mb_str = self.rom_size_var.get().replace("MB", "")
        effective_max = ((int(mb_str) * 1024 * 1024) // (512 * 1024) - 1) * 61 * 8192
        
        if total_bytes_est > effective_max:
            ans = messagebox.askyesno("容量超限警告", "⚠️ 预计容量超过所选ROM可用上限！\n\n是否继续强制生成？\n(系统将自动截取能放下的部分)")
            if not ans: return
            
        self.compile_btn.config(state="disabled", text="正在高压打包...")
        self.log_text.config(state='normal')
        self.log_text.delete(1.0, tk.END)
        self.log_text.config(state='disabled')
        threading.Thread(target=self.do_compilation, daemon=True).start()

    def do_compilation(self):
        try:
            rate_idx = self.rate_cb.current()
            freq_hz = DPCM_FREQS[rate_idx]
            self.log_message(f"[*] 开始打包曲目 (DPCM 等级 {rate_idx}, {freq_hz/1000:.2f}kHz)")
            
            self.log_message("[*] 正在渲染核心字库...")
            sys_font = ImageFont.truetype(self.font_path, 16)
            main_chr_data = bytearray()
            for c in STATIC_ASCII_MAIN: main_chr_data.extend(render_char_to_tiles(c, sys_font, is_ascii=True))
            for c in STATIC_CHINESE_MAIN: main_chr_data.extend(render_char_to_tiles(c, sys_font, is_ascii=False))
            main_chr_data.extend(b'\x00' * (4096 - len(main_chr_data)))
            with open(os.path.join(self.src_dir, "main_font.chr"), "wb") as f: f.write(main_chr_data)
            
            target_mb = int(self.rom_size_var.get().replace("MB", ""))
            max_superbanks = target_mb * 1024 * 1024 // (512 * 1024)
            max_chunks = (max_superbanks - 1) * 61
            
            superbank_idx = 1
            subbank_idx = 0
            
            toc_start_sbk, toc_start_sub, toc_end_sbk, toc_end_sub = [], [], [], []
            track_total_m, track_total_s = [], []
            
            all_audio_banks = []
            actual_included_tracks = []
            global_chunk_count = 0
            
            for i, t in enumerate(self.tracks):
                if global_chunk_count >= max_chunks:
                    self.log_message(f"⚠️ ROM已满！第 {i+1} 首及以后的歌曲被安全忽略。")
                    break
                    
                a_name = t['custom_artist'] if t['custom_artist'] else "未知歌手"
                t_name = t['custom_name'] if t['custom_name'] else t['original_name']
                
                self.log_message(f"    -> 正在处理: {a_name} - {t_name}")
                
                dyn_chr_data = bytearray()
                # 拿掉 [:10] 封印，将字数计算权力移交给字模渲染器的 160 像素安全防线
                dyn_chr_data.extend(render_string_to_tiles(a_name, sys_font))
                dyn_chr_data.extend(render_string_to_tiles(t_name, sys_font))
                dyn_chr_data.extend(b'\x00' * (8192 - len(dyn_chr_data)))
                track_banks = [dyn_chr_data]

                temp_raw = os.path.join(self.src_dir, f"temp_{i}.pcm")
                channel_mode = self.channel_mode_var.get()
                af_filter = f"aresample={freq_hz},acompressor=ratio=4:attack=5:release=50,lowpass=f={freq_hz//2}"
                ffmpeg_cmd = [self.ffmpeg_path, "-y", "-i", t['path']]
                if channel_mode == "仅左声道": ffmpeg_cmd.extend(["-af", af_filter + ",pan=mono|c0=FL"])
                elif channel_mode == "仅右声道": ffmpeg_cmd.extend(["-af", af_filter + ",pan=mono|c0=FR"])
                else: ffmpeg_cmd.extend(["-ac", "1", "-af", af_filter])
                ffmpeg_cmd.extend(["-f", "u8", "-ar", str(freq_hz), temp_raw])
                
                subprocess.run(ffmpeg_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW, check=True)

                with open(temp_raw, "rb") as f: pcm_data = f.read()
                os.remove(temp_raw)
                
                dpcm_data = bytearray()
                level = (pcm_data[0] >> 1) if pcm_data else 64
                for idx in range(0, len(pcm_data), 8):
                    byte_val = 0
                    for bit in range(8):
                        target = (pcm_data[idx+bit] >> 1) if idx+bit < len(pcm_data) else level
                        if target > level:
                            byte_val |= (1 << bit)
                            if level <= 125: level += 2
                        else:
                            if level >= 2: level -= 2
                    dpcm_data.append(byte_val)

                idx = 0
                while idx < len(dpcm_data):
                    bank = bytearray()
                    for _ in range(2):
                        c = dpcm_data[idx : idx+4081]
                        c += bytes([0x00] * (4081 - len(c)))
                        idx += 4081
                        bank.extend(c)
                        bank.extend(bytes([0x00] * 15))
                    track_banks.append(bank)

                is_full = False
                if global_chunk_count + len(track_banks) > max_chunks:
                    allowed_chunks = max_chunks - global_chunk_count
                    track_banks = track_banks[:allowed_chunks]
                    dur = ((allowed_chunks - 1) * 8162) * 8 // freq_hz 
                    self.log_message(f"⚠️ 第 {i+1} 首歌被强行截断，因为ROM已经塞满！")
                    is_full = True
                else:
                    dur = (len(track_banks) - 1) * 8162 * 8 // freq_hz
                
                track_total_m.append(f"${dur // 60:02X}")
                track_total_s.append(f"${dur % 60:02X}")

                toc_start_sbk.append(f"${superbank_idx:02X}")
                toc_start_sub.append(f"${subbank_idx:02X}")
                
                for bank in track_banks:
                    all_audio_banks.append(bank)
                    global_chunk_count += 1
                    subbank_idx += 1
                    if subbank_idx >= 61:
                        subbank_idx = 0
                        superbank_idx += 1
                        
                toc_end_sbk.append(f"${superbank_idx:02X}")
                toc_end_sub.append(f"${subbank_idx:02X}")
                actual_included_tracks.append(t)
                
                if is_full:
                    break

            total_superbanks = max(1, math.ceil(global_chunk_count / 61))

            self.log_message("[*] 正在编译 M342 Init 蹦床...")
            res = subprocess.run([self.asm6f_path, "m342_multi_dpcm_init.asm", "boot.bin"], cwd=self.src_dir, creationflags=CREATE_NO_WINDOW)
            if res.returncode != 0: raise Exception("boot.bin 编译失败")
            with open(os.path.join(self.src_dir, "boot.bin"), "rb") as f: boot_bank = f.read()
            boot_bank = boot_bank.ljust(8192, b'\x00')[-8192:]

            self.log_message("[*] 正在组装 32KB 超大主引擎内存排版...")
            with open(os.path.join(self.src_dir, "m342_multi_dpcm_main.asm"), "r", encoding="utf-8") as f: asm_code = f.read()

            def fmt_arr(arr):
                chunks = [", ".join(arr[i:i+16]) for i in range(0, len(arr), 16)]
                return "\n    .byte ".join(chunks)

            asm_code = asm_code.replace("{DPCM_RATE}", f"${rate_idx:02X}")
            asm_code = asm_code.replace("{TRACK_COUNT}", f"${len(actual_included_tracks):02X}")
            asm_code = asm_code.replace("{TOC_START_SBK}", fmt_arr(toc_start_sbk))
            asm_code = asm_code.replace("{TOC_START_SUB}", fmt_arr(toc_start_sub))
            asm_code = asm_code.replace("{TOC_END_SBK}", fmt_arr(toc_end_sbk))
            asm_code = asm_code.replace("{TOC_END_SUB}", fmt_arr(toc_end_sub))
            
            asm_code = asm_code.replace("{TRACK_TOTAL_M}", "track_total_m:\n    .byte " + ",".join(track_total_m))
            asm_code = asm_code.replace("{TRACK_TOTAL_S}", "track_total_s:\n    .byte " + ",".join(track_total_s))

            temp_main = os.path.join(self.src_dir, "temp_main.asm")
            with open(temp_main, "w", encoding="utf-8") as f: f.write(asm_code)

            self.log_message("[*] 正在编译 M342 32KB 主引擎块...")
            res = subprocess.run([self.asm6f_path, "temp_main.asm", "main.bin"], cwd=self.src_dir, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
            if res.returncode != 0: raise Exception(f"main.bin 编译失败\n{res.stderr}\n{res.stdout}")
            
            with open(os.path.join(self.src_dir, "main.bin"), "rb") as f: full_main = f.read()
            if len(full_main) < 32768: full_main = full_main.ljust(32768, b'\x00')
            
            chunk_62 = full_main[0x0000:0x2000]
            chunk_61 = full_main[0x2000:0x4000]
            chunk_63 = full_main[0x6000:0x8000]

            self.log_message("[*] 正在执行无缝内存装配交织融合...")
            prg_rom = bytearray()
            for i in range(64): prg_rom.extend(boot_bank)

            chunk_idx = 0
            for sb in range(1, total_superbanks + 1):
                for i in range(64):
                    if i < 61:
                        if chunk_idx < len(all_audio_banks):
                            prg_rom.extend(all_audio_banks[chunk_idx])
                            chunk_idx += 1
                        else:
                            prg_rom.extend(b'\x00' * 8192)
                    elif i == 61: prg_rom.extend(chunk_61)
                    elif i == 62: prg_rom.extend(chunk_62)
                    elif i == 63: prg_rom.extend(chunk_63)

            if self.align_rom_var.get():
                target_bytes = target_mb * 1024 * 1024
                if len(prg_rom) < target_bytes:
                    self.log_message(f"📦 执行实体卡物理对齐: 填充 {target_bytes - len(prg_rom)} 字节 (0xFF)...")
                    prg_rom.extend(b'\xFF' * (target_bytes - len(prg_rom)))

            prg_lsb, prg_msb, final_valid_bytes = self.get_prg_header_bytes(len(prg_rom))
            if len(prg_rom) < final_valid_bytes:
                self.log_message(f"⚠️ 触发 NES 2.0 指数容量规范，强制补齐至 {final_valid_bytes//1024//1024}MB...")
                prg_rom.extend(b'\xFF' * (final_valid_bytes - len(prg_rom)))

            header = bytearray([
                0x4E, 0x45, 0x53, 0x1A, 
                prg_lsb, 0x00, 
                0x60, 0x58, 0x01, 
                prg_msb, 0x00, 0x07, 0x00, 0x00, 0x00, 0x00
            ])

            final_out = os.path.join(self.base_dir, f"ALBUM_M342_DPCM_{len(actual_included_tracks)}T_{freq_hz}Hz.nes")
            with open(final_out, "wb") as f:
                f.write(header)
                f.write(prg_rom)

            if self.auto_clean_var.get():
                for tmp_f in ["temp_main.asm", "boot.bin", "main.bin", "main_font.chr"]:
                    tmp_p = os.path.join(self.src_dir, tmp_f)
                    if os.path.exists(tmp_p): os.remove(tmp_p)

            self.log_message(f"✅ 编译完成！文件保存为：{os.path.basename(final_out)}")
            self.root.after(0, lambda: messagebox.showinfo("完成", f"M342 DPCM 中文双字库多曲目专辑生成完毕！\n共成功装载 {len(actual_included_tracks)} 首歌。"))

        except Exception as e:
            import traceback
            err = traceback.format_exc()
            self.log_message(f"❌ 错误: {str(e)}")
            self.root.after(0, lambda: messagebox.showerror("错误", err))
        finally:
            self.root.after(0, lambda: self.compile_btn.config(state="normal", text="🚀 一键编译生成 NES"))

if __name__ == "__main__":
    app = NESDPCMAlbumCompilerGUI(tk.Tk())
    app.root.mainloop()