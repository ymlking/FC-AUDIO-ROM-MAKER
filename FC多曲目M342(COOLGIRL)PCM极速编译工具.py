#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 编译命令: pyinstaller --noconsole --onefile --name "FC多曲目M342(COOLGIRL)PCM极速编译工具" "FC多曲目M342(COOLGIRL)PCM极速编译工具.py"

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

PCM_FREQS = [str(round(1789773 / math.floor(1789773 / int((k * 1000) / 8)))) for k in range(32, 353, 8)]

# === 双独立字模库隔离 ===
STATIC_ASCII_BOOT = " ABCDEFGHIJKLMNOPQRSTUVWXYZ[]/()0123456789."
STATIC_CHINESE_BOOT = "操作说明上下切换曲目长按连左右快退进秒播放中暂停止模式请任意键入"

STATIC_ASCII_MAIN = " 0123456789:/[+]SELABTRMPCI_"
STATIC_CHINESE_MAIN = "歌手名时间曲目状态模式播放待机停止单顺序循环音频器暂切随"

DYN_MAX_LEN = 10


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


def build_boot_nametable_asm():
    """自动生成新版开机【操作说明】页面的 1024 字节 Nametable 汇编数据"""
    ascii_map = {}
    tile_idx = 0
    for c in STATIC_ASCII_BOOT:
        ascii_map[c] = (tile_idx, tile_idx + 1)
        tile_idx += 2

    cn_map = {}
    for c in STATIC_CHINESE_BOOT:
        cn_map[c] = (tile_idx, tile_idx + 1, tile_idx + 2, tile_idx + 3)
        tile_idx += 4

    grid = [[0] * 32 for _ in range(30)]

    def draw_text_row(row_y, text, center=True, start_x=2):
        total_w = sum(1 if ord(c) <= 127 else 2 for c in text)
        x = (32 - total_w) // 2 if center else start_x
        for c in text:
            if ord(c) <= 127:
                t_top, t_bot = ascii_map[c]
                if 0 <= x < 32:
                    grid[row_y][x] = t_top
                    grid[row_y + 1][x] = t_bot
                x += 1
            else:
                t0, t1, t2, t3 = cn_map[c]
                if 0 <= x + 1 < 32:
                    grid[row_y][x] = t0
                    grid[row_y][x + 1] = t1
                    grid[row_y + 1][x] = t2
                    grid[row_y + 1][x + 1] = t3
                x += 2

    draw_text_row(3, "操作说明", center=True)
    draw_text_row(7, "[上/下] 切换曲目(长按连切)", center=False, start_x=3)
    draw_text_row(10, "[左/右] 快退/快进5秒(播放)", center=False, start_x=3)
    draw_text_row(13, "[A] 播放/暂停  [B] 停止", center=False, start_x=3)
    draw_text_row(16, "[SELECT] 切换播放模式", center=False, start_x=3)
    draw_text_row(21, "请按任意键进入", center=True)
    draw_text_row(24, "MADE BY YMLKING 2026", center=True)

    lines = []
    flat = []
    for r in range(30):
        flat.extend(grid[r])
    flat.extend([0] * 64)
    for i in range(0, len(flat), 16):
        chunk = ",".join(f"${b:02X}" for b in flat[i:i + 16])
        lines.append(f"    .byte {chunk}")
    return "\n".join(lines)


class NESAlbumCompilerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("FC多曲目M342极速编译工具 - 全功能无爆音版")
        self.root.minsize(900, 650)

        self.style = ttk.Style()
        self.style.configure(".", font=("宋体", 10))
        self.style.configure("Title.TLabel", font=("宋体", 14, "bold"), foreground="#2c3e50")

        if getattr(sys, 'frozen', False):
            self.base_dir = os.path.dirname(sys.executable)
        else:
            self.base_dir = os.path.dirname(os.path.abspath(__file__))

        self.src_dir = os.path.join(self.base_dir, "src")
        self.ffmpeg_path = self.find_tool("ffmpeg")
        self.asm6f_path = self.find_tool("asm6f")

        self.tracks = []
        self.m342_bank_map = {
            "M342_7BPCM_8MB": 512, "M342_7BPCM_16MB": 1024, "M342_7BPCM_32MB": 2048,
            "M342_7BPCM_64MB": 4096, "M342_7BPCM_96MB": 6144, "M342_7BPCM_128MB": 8192
        }

        self.create_widgets()
        self.check_environment()

    def find_tool(self, tool_name):
        exe_name = f"{tool_name}.exe" if sys.platform == 'win32' else tool_name
        src_tool = os.path.join(self.src_dir, exe_name)
        if os.path.exists(src_tool): return src_tool
        base_tool = os.path.join(self.base_dir, exe_name)
        if os.path.exists(base_tool): return base_tool
        return tool_name

    def get_audio_duration(self, file_path):
        try:
            cmd = [self.ffmpeg_path, '-i', file_path]
            process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
            _, stderr = process.communicate()
            output = stderr.decode('utf-8', errors='ignore')
            import re
            match = re.search(r'Duration:\s*(\d+):(\d+):(\d+\.\d+)', output)
            if match:
                h, m, s = match.groups()
                return int(h) * 3600 + int(m) * 60 + float(s)
        except:
            pass
        return 0

    def get_nearest_valid_nes20_banks(self, banks):
        if banks < 4096: return banks
        target_bytes = banks * 16384
        best_size = float('inf')
        for m in range(4):
            multiplier = m * 2 + 1
            val = target_bytes / multiplier
            e = 0 if val <= 1 else math.ceil(math.log2(val))
            size = multiplier * (2 ** e)
            if size < best_size: best_size = size
        return int(best_size // 16384)

    def get_prg_header_bytes(self, banks):
        if banks < 4096:
            return (banks & 0xFF), ((banks >> 8) & 0x0F)
        else:
            size_bytes = banks * 16384
            for m in range(4):
                multiplier = m * 2 + 1
                if size_bytes % multiplier == 0:
                    base = size_bytes // multiplier
                    if (base & (base - 1)) == 0 and base > 0:
                        e = int(math.log2(base))
                        if e <= 63: return ((e << 2) | m), 0x0F
            return 0xFF, 0x0F

    def create_widgets(self):
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=15)

        title_label = ttk.Label(main_frame, text="FC M342 专辑制作工具 (全功能无爆音版)", style="Title.TLabel")
        title_label.pack(pady=(0, 15))

        list_outer_frame = ttk.LabelFrame(main_frame, text="播放列表 (最多 32 首)", padding="10")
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

        ttk.Button(btn_frame, text="添加曲目...", command=self.add_track).pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="移除选中", command=self.remove_track).pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="上移", command=lambda: self.move_track(-1)).pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="下移", command=lambda: self.move_track(1)).pack(fill=tk.X, pady=2)
        ttk.Button(btn_frame, text="清空列表", command=self.clear_tracks).pack(fill=tk.X, pady=2)

        edit_frame = ttk.LabelFrame(list_outer_frame, text="单曲信息编辑", padding="10")
        edit_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=False, ipadx=10)

        self.edit_orig_name_var = tk.StringVar(value="[未选择曲目]")
        ttk.Label(edit_frame, text="原始名称 (可复制):").pack(anchor=tk.W)
        self.orig_name_entry = ttk.Entry(edit_frame, textvariable=self.edit_orig_name_var, state="readonly", width=25)
        self.orig_name_entry.pack(fill=tk.X, pady=(0, 5))

        ttk.Label(edit_frame, text="歌手 (最多10字):").pack(anchor=tk.W)
        self.edit_custom_artist_var = tk.StringVar()
        self.artist_entry = ttk.Entry(edit_frame, textvariable=self.edit_custom_artist_var, width=25)
        self.artist_entry.pack(fill=tk.X, pady=2)

        ttk.Label(edit_frame, text="歌名 (最多10字):").pack(anchor=tk.W, pady=(5, 0))
        self.edit_custom_name_var = tk.StringVar()
        ttk.Entry(edit_frame, textvariable=self.edit_custom_name_var, width=25).pack(fill=tk.X, pady=2)

        ttk.Button(edit_frame, text="保存修改", command=self.save_track_edit).pack(pady=(10, 0))

        param_frame = ttk.LabelFrame(main_frame, text="全局编码参数", padding="10")
        param_frame.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(param_frame, text="容量上限:").pack(side=tk.LEFT)
        self.rom_type_var = tk.StringVar(value="M342_7BPCM_32MB")
        rom_options = list(self.m342_bank_map.keys())
        ttk.Combobox(param_frame, textvariable=self.rom_type_var, values=rom_options, width=18, state="readonly").pack(side=tk.LEFT, padx=(5, 10))

        ttk.Label(param_frame, text="硬件采样率:").pack(side=tk.LEFT)
        self.bitrate_var = tk.StringVar(value=PCM_FREQS[28])
        ttk.Combobox(param_frame, textvariable=self.bitrate_var, values=PCM_FREQS, width=8, state="readonly").pack(side=tk.LEFT, padx=(5, 2))
        ttk.Label(param_frame, text="Hz").pack(side=tk.LEFT, padx=(0, 15))

        ttk.Label(param_frame, text="声道模式:").pack(side=tk.LEFT)
        self.channel_mode_var = tk.StringVar(value="复合单声道")
        ttk.Combobox(param_frame, textvariable=self.channel_mode_var, values=["复合单声道", "仅左声道", "仅右声道"], width=12, state="readonly").pack(side=tk.LEFT, padx=(5, 15))

        action_frame = ttk.Frame(main_frame)
        action_frame.pack(fill=tk.X, pady=(0, 5))

        self.align_rom_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(action_frame, text="强制对齐容量并填充静音", variable=self.align_rom_var).pack(side=tk.LEFT)

        self.auto_clean_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(action_frame, text="清理临时文件", variable=self.auto_clean_var).pack(side=tk.LEFT, padx=(15, 0))

        self.compile_btn = ttk.Button(action_frame, text="一键打包数字专辑", command=self.start_compilation, width=20)
        self.compile_btn.pack(side=tk.RIGHT)

        self.est_btn = ttk.Button(action_frame, text="ROM容量估算", command=self.show_estimation, width=15)
        self.est_btn.pack(side=tk.RIGHT, padx=(10, 10))

        log_frame = ttk.LabelFrame(main_frame, text="操作日志", padding="5")
        log_frame.pack(fill=tk.BOTH, expand=True)
        self.log_text = scrolledtext.ScrolledText(log_frame, wrap=tk.WORD, font=("宋体", 9), height=6)
        self.log_text.pack(fill=tk.BOTH, expand=True)
        self.log_text.tag_config("info", foreground="black")
        self.log_text.tag_config("success", foreground="green")
        self.log_text.tag_config("error", foreground="red")

    def check_environment(self):
        self.log_message("==== 环境自检 ====", "info")
        if not os.path.exists(self.src_dir):
            self.log_message("❌ 未找到 src 文件夹！", "error")
        if not os.path.exists(self.ffmpeg_path):
            self.log_message("❌ 未找到 FFmpeg！", "error")
        if not os.path.exists(self.asm6f_path):
            self.log_message("❌ 未找到 ASM6f！", "error")
        if not os.path.exists(os.path.join(self.src_dir, "font.otf")):
            self.log_message("⚠️ 未找到 font.otf 字体文件！", "error")
        self.log_message("✅ 就绪，等待操作...", "info")

    def log_message(self, message, tag="info"):
        self.log_text.insert(tk.END, message + "\n", tag)
        self.log_text.see(tk.END)

    def refresh_listbox(self):
        self.track_listbox.delete(0, tk.END)
        for i, t in enumerate(self.tracks):
            has_custom = bool(t['custom_name'] or t['custom_artist'])
            if has_custom:
                artist = t['custom_artist'] if t['custom_artist'] else "未知歌手"
                name = t['custom_name'] if t['custom_name'] else t['original_name']
                display_name = f"{artist} - {name}"
            else:
                display_name = t['original_name']

            mm = int(t['duration'] // 60)
            ss = int(t['duration'] % 60)
            self.track_listbox.insert(tk.END, f"{i+1}. [{mm:02d}:{ss:02d}] {display_name}")

    def on_track_select(self, event):
        sel = self.track_listbox.curselection()
        if len(sel) == 1:
            idx = sel[0]
            t = self.tracks[idx]
            self.edit_orig_name_var.set(t['original_name'])
            self.edit_custom_name_var.set(t['custom_name'])
            self.edit_custom_artist_var.set(t['custom_artist'])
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
            self.track_listbox.selection_set(idx)
            self.track_listbox.activate(idx)
            self.track_listbox.see(idx)
            self.track_listbox.focus_set()
        elif len(sel) > 1:
            messagebox.showinfo("提示", "单选后操作。")

    def add_track(self):
        if len(self.tracks) >= 32:
            return messagebox.showwarning("限制", "最多支持添加 32 首曲目！")
        files = filedialog.askopenfilenames(title="选择音频文件", filetypes=[("音频", "*.mp3 *.wav *.flac *.m4a *.ogg")])
        for f in files:
            if len(self.tracks) < 32:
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
                    'duration': dur
                })
        self.refresh_listbox()

    def remove_track(self):
        sel = self.track_listbox.curselection()
        if not sel: return
        min_idx = min(sel)
        for idx in sorted(sel, reverse=True):
            self.tracks.pop(idx)
        self.refresh_listbox()
        if self.tracks:
            new_focus = min(min_idx, len(self.tracks) - 1)
            self.track_listbox.selection_set(new_focus)
            self.track_listbox.see(new_focus)
        self.edit_orig_name_var.set("[未选择曲目]")
        self.edit_custom_name_var.set("")
        self.edit_custom_artist_var.set("")

    def move_track(self, direction):
        sel = self.track_listbox.curselection()
        if not sel: return
        indices = sorted(list(sel), reverse=(direction == 1))
        new_sel = []
        for idx in indices:
            target = idx + direction
            if 0 <= target < len(self.tracks):
                self.tracks[idx], self.tracks[target] = self.tracks[target], self.tracks[idx]
                new_sel.append(target)
            else:
                new_sel.append(idx)
        self.refresh_listbox()
        for idx in new_sel:
            self.track_listbox.selection_set(idx)
        if new_sel:
            self.track_listbox.see(new_sel[0])

    def clear_tracks(self):
        self.tracks.clear()
        self.refresh_listbox()

    def calculate_estimation(self):
        if not self.tracks: return None
        sample_rate = int(self.bitrate_var.get())
        rom_type = self.rom_type_var.get()
        max_allowed_banks = self.m342_bank_map[rom_type]
        total_banks = 8
        for t in self.tracks:
            bytes_needed = int(t['duration'] * sample_rate) + 1280
            banks_needed = math.ceil(bytes_needed / 16384)
            total_banks += banks_needed
        return total_banks * 16 / 1024, max_allowed_banks * 16 / 1024

    def show_estimation(self):
        res = self.calculate_estimation()
        if res:
            est_mb, max_mb = res
            if est_mb > max_mb: messagebox.showwarning("警告", f"预计占用: {est_mb:.2f} MB\n超出了容量上限！")
            else: messagebox.showinfo("结果", f"预计占用: {est_mb:.2f} MB\n容量充足。")

    def start_compilation(self):
        if not self.tracks: return
        res = self.calculate_estimation()
        if res and res[0] > res[1]:
            if not messagebox.askyesno("警告", "容量超限，末尾将被截断。是否继续？"): return
        self.compile_btn.config(state="disabled", text="正在打包中...")
        threading.Thread(target=self.do_compilation, daemon=True).start()

    def format_toc(self, toc_list):
        res = ""
        for i in range(0, len(toc_list), 8):
            chunk = ",".join(toc_list[i:i + 8])
            if i == 0: res += chunk
            else: res += f"\n    .byte {chunk}"
        return res

    def do_compilation(self):
        def log(msg, tag="info"):
            self.root.after(0, lambda m=msg, t=tag: self.log_message(m, t))

        try:
            sample_rate = int(self.bitrate_var.get())
            rom_type = self.rom_type_var.get()
            max_allowed_banks = self.m342_bank_map[rom_type]
            channel_mode = self.channel_mode_var.get()
            align_flag = self.align_rom_var.get()
            auto_clean = self.auto_clean_var.get()

            log(f"\n[*] 开始制作 M342 全功能无爆音专辑 | 采样率: {sample_rate} Hz | 曲目: {len(self.tracks)}")
            font_path = os.path.join(self.src_dir, "font.otf")
            sys_font = ImageFont.truetype(font_path, 16)

            log("[*] 正在渲染开机操作说明页专属字库...")
            boot_chr_data = bytearray()
            for c in STATIC_ASCII_BOOT: boot_chr_data.extend(render_char_to_tiles(c, sys_font, is_ascii=True))
            for c in STATIC_CHINESE_BOOT: boot_chr_data.extend(render_char_to_tiles(c, sys_font, is_ascii=False))
            boot_chr_data.extend(b'\x00' * (4096 - len(boot_chr_data)))
            with open(os.path.join(self.src_dir, "boot_font.chr"), "wb") as f: f.write(boot_chr_data)

            log("[*] 正在渲染音频播放器核心字库...")
            main_chr_data = bytearray()
            for c in STATIC_ASCII_MAIN: main_chr_data.extend(render_char_to_tiles(c, sys_font, is_ascii=True))
            for c in STATIC_CHINESE_MAIN: main_chr_data.extend(render_char_to_tiles(c, sys_font, is_ascii=False))
            main_chr_data.extend(b'\x00' * (4096 - len(main_chr_data)))
            with open(os.path.join(self.src_dir, "main_font.chr"), "wb") as f: f.write(main_chr_data)

            combined_pcm = bytearray()
            toc_starts_l, toc_starts_h, toc_ends_l, toc_ends_h = [], [], [], []
            toc_end_pages = []
            track_mins, track_secs = [], []
            track_tot_l, track_tot_h = [], []
            actual_included_tracks = []
            current_bank = 8

            for i, t in enumerate(self.tracks):
                if current_bank >= max_allowed_banks:
                    log(f"⚠️ 容量已满，第 {i+1} 首及之后的曲目被忽略！", "error")
                    break

                log(f"    -> 生成动态字模并重采样曲目 {i+1} / {len(self.tracks)}...")

                dyn_chr_data = bytearray()
                a_name = t['custom_artist'] if t['custom_artist'] else "未知歌手"
                t_name = t['custom_name'] if t['custom_name'] else t['original_name']
                dyn_chr_data.extend(render_string_to_tiles(a_name, sys_font))
                dyn_chr_data.extend(render_string_to_tiles(t_name, sys_font))

                temp_raw = os.path.join(self.src_dir, f"temp_raw_{i}.pcm")
                ffmpeg_cmd = [self.ffmpeg_path, "-y", "-i", t['path'], "-f", "u8", "-ar", str(sample_rate)]
                resample_flt = "volume=0.98,aresample=filter_size=64:phase_shift=10:dither_method=triangular"
                if channel_mode == "仅左声道":
                    ffmpeg_cmd.extend(["-af", f"pan=mono|c0=FL,{resample_flt}"])
                elif channel_mode == "仅右声道":
                    ffmpeg_cmd.extend(["-af", f"pan=mono|c0=FR,{resample_flt}"])
                else:
                    ffmpeg_cmd.extend(["-ac", "1", "-af", resample_flt])
                ffmpeg_cmd.append(temp_raw)

                subprocess.run(ffmpeg_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)

                with open(temp_raw, "rb") as f: data = f.read()
                pcm_7bit = bytearray([b >> 1 for b in data])
                pcm_7bit = dyn_chr_data + pcm_7bit

                # 严格按对齐前的真实音频字节计算时长与精确结束页
                max_track_bytes = (max_allowed_banks - current_bank) * 16384
                if len(pcm_7bit) > max_track_bytes:
                    log(f"⚠️ 曲目 {i+1} 触及容量上限，执行尾部截断！", "error")
                    pcm_7bit = pcm_7bit[:max_track_bytes]

                real_total_bytes = len(pcm_7bit)
                real_audio_bytes = max(0, real_total_bytes - 1280)
                real_duration = max(1, real_audio_bytes // sample_rate)
                if real_duration > 5999:
                    real_duration = 5999

                real_total_pages = max(6, math.ceil(real_total_bytes / 256))
                rem_pages = real_total_pages % 64
                if sample_rate <= 14500:
                    if rem_pages == 0 or rem_pages >= 60:
                        end_page_byte = 0xC0
                    else:
                        end_page_byte = max(0x84, 0x80 + rem_pages)
                else:
                    if rem_pages == 0 or rem_pages >= 56:
                        end_page_byte = 0xC0
                    else:
                        end_page_byte = max(0x81, 0x80 + rem_pages - 2)
                toc_end_pages.append(f"${end_page_byte:02X}")

                # 补齐 16KB Bank 边界静音（不再计入时长，且播放将在 end_page 精准结束）
                remainder = len(pcm_7bit) % 16384
                if remainder != 0:
                    pcm_7bit.extend(b'\x40' * (16384 - remainder))

                banks_needed = len(pcm_7bit) // 16384
                start_bank = current_bank
                end_bank = current_bank + banks_needed

                track_mins.append(f"${int(real_duration // 60):02X}")
                track_secs.append(f"${int(real_duration % 60):02X}")
                track_tot_l.append(f"${real_duration & 0xFF:02X}")
                track_tot_h.append(f"${(real_duration >> 8) & 0xFF:02X}")

                toc_starts_l.append(f"${start_bank & 0xFF:02X}")
                toc_starts_h.append(f"${(start_bank >> 8) & 0xFF:02X}")
                toc_ends_l.append(f"${end_bank & 0xFF:02X}")
                toc_ends_h.append(f"${(end_bank >> 8) & 0xFF:02X}")

                combined_pcm.extend(pcm_7bit)
                actual_included_tracks.append(t)
                current_bank = end_bank
                if auto_clean: os.remove(temp_raw)

            actual_total_banks = current_bank
            track_count = len(actual_included_tracks)

            final_target_banks = max_allowed_banks if align_flag else self.get_nearest_valid_nes20_banks(max(16, actual_total_banks))
            target_audio_size = (final_target_banks - 8) * 16384
            if target_audio_size > len(combined_pcm):
                log("[*] 正在对齐 ROM 尾部并填充静音...")
                combined_pcm.extend(b'\x40' * (target_audio_size - len(combined_pcm)))

            # =========================================================================
            # [M342 全功能零抖动引擎生成器]
            # 零页热核 ($0050) + 页内极速按键/SELECT ($0200, 全码率<=65ms响应)
            # + 双沿防花屏时间刷屏 ($0400) + 无缝模式刷屏 ($0150)
            # + 跨Bank ($0300) + 曲尾精确停播 ($0500) + 0抖动计时器 ($0700+$0620)
            # =========================================================================
            pages_per_sec_int = sample_rate // 256
            pages_per_sec_frac = sample_rate % 256
            banks_per_sec = pages_per_sec_int // 64
            pages_mod64_per_sec = pages_per_sec_int % 64
            low_rate_2x_pad = (sample_rate <= 8500)
            low_rate_fast_tmr = (sample_rate <= 14500)
            default_hub_limit = "$BC" if low_rate_fast_tmr else "$A6"
            full_bank_wait_target = "$C0" if low_rate_fast_tmr else "$B8"
            end_hub_margin = "$04" if low_rate_fast_tmr else "$12"

            def build_delay_macro(rem_cycles, loop_label):
                if rem_cycles <= 1:
                    return ""
                macro_map = {
                    0: "",
                    2: "    NOP\n",
                    3: "    LDA $00\n",
                    4: "    NOP\n    NOP\n",
                    5: "    NOP\n    LDA $00\n",
                    6: "    LDA $00\n    LDA $00\n",
                    7: "    PHA\n    PLA\n",
                    8: "    NOP\n    LDA $00\n    LDA $00\n"
                }
                if rem_cycles <= 28:
                    code = ""
                    rc = rem_cycles
                    while rc >= 7 and rc != 8:
                        code += "    PHA\n    PLA\n"
                        rc -= 7
                    code += macro_map.get(rc, "")
                    return code
                else:
                    x_val = (rem_cycles - 1) // 5
                    m_val = rem_cycles - (5 * x_val + 1)
                    if m_val == 1:
                        x_val -= 1
                        m_val += 5
                    code = (
                        f"    LDX #${x_val:02X}\n"
                        f"{loop_label}:\n"
                        "    DEX\n"
                        f"    BNE {loop_label}\n"
                    )
                    code += macro_map.get(m_val, "")
                    return code

            def build_delay_preserve_x(rem_cycles, loop_label):
                if rem_cycles <= 28:
                    return build_delay_macro(rem_cycles, loop_label)
                return (
                    "    STX TEMP_D\n"
                    + build_delay_macro(rem_cycles - 6, loop_label)
                    + "    LDX TEMP_D\n"
                )

            def get_region_timing(cpu_freq, region_id):
                if region_id == "ntsc":
                    c_base = round(cpu_freq / sample_rate)
                    dda_step = 0
                else:
                    fc = cpu_freq / sample_rate
                    c_base = math.floor(fc)
                    dda_samples = 235.0 if low_rate_2x_pad else 245.0
                    dda_step = round((fc - c_base) * 256 * (256.0 / dda_samples))
                    if dda_step >= 256:
                        c_base += 1
                        dda_step = 0
                return c_base, dda_step

            c_ntsc, dda_ntsc = get_region_timing(1789773, "ntsc")
            c_pal, dda_pal = get_region_timing(1662607, "pal")
            c_dendy, dda_dendy = get_region_timing(1773448, "dendy")
            pal_shift_1c = False

            def build_region_pack(region_id, c_base, dda_step):
                R = region_id.upper()
                is_ntsc = (region_id == "ntsc")
                rem_40 = max(0, c_base - 40)

                if low_rate_2x_pad:
                    pad_chk_asm = (
                        "    TYA\n"
                        "    AND #$7F\n"
                        "    CMP #$40\n"
                        f"    BEQ pad_tramp_{region_id}\n"
                    )
                    pad_chk_not_taken = 8
                    pad_chk_taken = 9
                else:
                    pad_chk_asm = (
                        "    CPY #$80\n"
                        f"    BEQ pad_tramp_{region_id}\n"
                    )
                    pad_chk_not_taken = 4
                    pad_chk_taken = 5

                if is_ntsc:
                    rem_main = max(0, c_base - (16 + pad_chk_not_taken))
                    pad_entry_used = 14 + pad_chk_taken + 3
                    rem_vbl_poll = max(0, c_base - 22)
                    rem_vbl_hit = max(0, c_base - 25)
                    rem_vbl_skip = max(0, c_base - 28)
                    dda_block_main = ""
                    dda_block_poll = ""
                else:
                    rem_main = max(0, c_base - (29 + pad_chk_not_taken))
                    pad_entry_used = 27 + pad_chk_taken + 3
                    rem_vbl_poll = max(0, c_base - 35)
                    rem_vbl_hit = max(0, c_base - 38)
                    rem_vbl_skip = max(0, c_base - 41)
                    dda_block_main = (
                        "    LDA $10\n"
                        "    CLC\n"
                        f"    ADC #${dda_step:02X}\n"
                        "    STA $10\n"
                        f"    BCC no_ext_m_{R}\n"
                        "    NOP\n"
                        f"no_ext_m_{R}:\n"
                    )
                    dda_block_poll = (
                        "    LDA $10\n"
                        "    CLC\n"
                        f"    ADC #${dda_step:02X}\n"
                        "    STA $10\n"
                        f"    BCC no_ext_p_{R}\n"
                        "    NOP\n"
                        f"no_ext_p_{R}:\n"
                    )

                if low_rate_fast_tmr:
                    # 低码率 (<= 14500Hz): $005F 为 40c 标准入口，$0062 为 105c 3页极速计时入口
                    common_zp_entry = (
                        f"    JMP common_dly43_{region_id}\n"
                        f"    JMP common_dly105_{region_id}\n"
                        f"common_dly43_{region_id}:\n"
                        + build_delay_macro(c_base - 40, f"dly43_{region_id}")
                        + "    JMP $0050\n"
                        f"common_dly105_{region_id}:\n"
                        + build_delay_macro(c_base - 105, f"dly105_{region_id}")
                        + "    JMP $0050\n"
                    )
                else:
                    common_zp_entry = (
                        f"common_delay_{region_id}:\n"
                        + build_delay_macro(rem_40, f"dly40_{region_id}")
                        + "    JMP $0050\n"
                    )

                zp_code = f"""
zp_routine_{region_id}_rom:
.base $0050
ram_loop_{region_id}:
    LDA $8500, Y
    STA $4011
    INY
ram_bne_{region_id}:
    BNE normal_path_{region_id}
pc_jmp_{region_id}:
    JMP $0700
entry_{region_id}:
    JMP do_map_{region_id}
{common_zp_entry}normal_path_{region_id}:
{dda_block_main}{pad_chk_asm}{build_delay_macro(rem_main, f"dlym_{region_id}")}    JMP $0050
pad_tramp_{region_id}:
    JMP $0200
normal_vbl_poll_{region_id}:
{dda_block_poll}    BIT $2002
    BMI vbl_hit_{region_id}
{build_delay_macro(rem_vbl_poll, f"dlyp_{region_id}")}    JMP $0050
vbl_hit_{region_id}:
    CPY #234
    BCS vbl_skip_{region_id}
{build_delay_macro(rem_vbl_hit, f"dlyh_{region_id}")}    LDA ($51), Y
    STA $4011
    INY
    JMP $0400
vbl_skip_{region_id}:
{build_delay_macro(rem_vbl_skip, f"dlys_{region_id}")}    JMP $0050
do_map_{region_id}:
    LDA #(normal_path_{region_id} - ram_bne_{region_id} - 2)
    STA NORM_BNE_VAL
    STA $58
    LDA #(normal_vbl_poll_{region_id} - ram_bne_{region_id} - 2)
    STA POLL_BNE_VAL
    LDA CURRENT_BANK_H
    STA $5000
    LDA CURRENT_BANK_L
    STA $5001
    LDA CUR_PAGE
    STA $52
    LDY CUR_OFF
    JMP $0050
.pad $0100
.base zp_routine_{region_id}_rom + $B0
"""

                # --- 1. $0400 双沿防花屏动态时间刷屏 (首沿丢弃，次沿精准开写) ---
                p4_head = (
                    "    LDA VBL_STAGE\n"
                    f"    BNE p4_edge2_{region_id}\n"
                    "    INC VBL_STAGE\n"
                    + build_delay_macro(c_base - 26, f"p4_e1_{region_id}")
                    + "    JMP $0050\n"
                    f"p4_edge2_{region_id}:\n"
                    "    LDA #$00\n"
                    "    STA VBL_STAGE\n"
                    "    LDA MODE_DIRTY\n"
                    f"    BEQ p4_time_{region_id}\n"
                    "    JMP $0150\n"
                    f"p4_time_{region_id}:\n"
                    + build_delay_macro(c_base - 31, f"p4_e2_{region_id}")
                    + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                )

                if c_base >= 135:
                    p4_body = (
                        p4_head
                        + "    LDA #$21\n    STA $2006\n    LDA #$69\n    STA $2006\n"
                        "    LDA $33\n    STA $2007\n    LDA $35\n    STA $2007\n"
                        "    LDA #$16\n    STA $2007\n    LDA $37\n    STA $2007\n    LDA $39\n    STA $2007\n"
                        "    LDA #$21\n    STA $2006\n    LDA #$89\n    STA $2006\n"
                        "    LDA $34\n    STA $2007\n    LDA $36\n    STA $2007\n"
                        "    LDA #$17\n    STA $2007\n    LDA $38\n    STA $2007\n    LDA $3A\n    STA $2007\n"
                        "    LDA PPU_CTRL_VAL\n    STA $2000\n    LDA #$00\n    STA $2005\n    STA $2005\n"
                        "    LDA NORM_BNE_VAL\n    STA $58\n"
                        + build_delay_macro(c_base - 128, f"p4_one_{region_id}")
                        + "    JMP $0050\n"
                    )
                elif c_base >= 46:
                    p4_body = (
                        p4_head
                        + "    LDA #$21\n    STA $2006\n    LDA #$69\n    STA $2006\n"
                        "    NOP\n    NOP\n    NOP\n"
                        f"    JSR burst_dly_29_{region_id}\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA $33\n    STA $2007\n    LDA $35\n    STA $2007\n"
                        "    NOP\n    NOP\n"
                        f"    JSR burst_dly_29_{region_id}\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA #$16\n    STA $2007\n    LDA $37\n    STA $2007\n"
                        "    NOP\n    LDA $00\n"
                        f"    JSR burst_dly_29_{region_id}\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA $39\n    STA $2007\n    LDA #$21\n    STA $2006\n"
                        "    NOP\n    LDA $00\n"
                        f"    JSR burst_dly_29_{region_id}\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA #$89\n    STA $2006\n    LDA $34\n    STA $2007\n"
                        "    NOP\n    LDA $00\n"
                        f"    JSR burst_dly_29_{region_id}\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA $36\n    STA $2007\n    LDA #$17\n    STA $2007\n"
                        "    NOP\n    LDA $00\n"
                        f"    JSR burst_dly_29_{region_id}\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA $38\n    STA $2007\n    LDA $3A\n    STA $2007\n"
                        "    NOP\n    NOP\n"
                        f"    JSR burst_dly_29_{region_id}\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    .byte $AD, $0D, $00\n    STA $2000\n    LDA #$00\n    STA $2005\n    STA $2005\n"
                        f"    JSR burst_dly_29_{region_id}\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA NORM_BNE_VAL\n    STA $58\n"
                        + build_delay_macro(c_base - 19, f"p4_s9_{region_id}")
                        + "    JMP $0050\n"
                        + f"burst_dly_29_{region_id}:\n"
                        + build_delay_macro(c_base - 41, f"p4_sub_{region_id}")
                        + "    RTS\n"
                    )
                else:
                    def step_dly(used_c, lbl):
                        return build_delay_macro(c_base - used_c, lbl)

                    p4_body = (
                        p4_head
                        + "    LDA #$21\n    STA $2006\n    LDA #$69\n    STA $2006\n"
                        + step_dly(23, f"p4_1_{region_id}")
                        + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA $33\n    STA $2007\n    LDA $35\n    STA $2007\n"
                        + step_dly(25, f"p4_2_{region_id}")
                        + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA #$16\n    STA $2007\n    LDA $37\n    STA $2007\n"
                        + step_dly(24, f"p4_3_{region_id}")
                        + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA $39\n    STA $2007\n    LDA #$21\n    STA $2006\n"
                        + step_dly(24, f"p4_4_{region_id}")
                        + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA #$89\n    STA $2006\n    LDA $34\n    STA $2007\n"
                        + step_dly(24, f"p4_5_{region_id}")
                        + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA $36\n    STA $2007\n    LDA #$17\n    STA $2007\n"
                        + step_dly(24, f"p4_6_{region_id}")
                        + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA $38\n    STA $2007\n    LDA $3A\n    STA $2007\n"
                        + step_dly(25, f"p4_7_{region_id}")
                        + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA PPU_CTRL_VAL\n    STA $2000\n    LDA #$00\n    STA $2005\n    STA $2005\n"
                        + step_dly(28, f"p4_8_{region_id}")
                        + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA NORM_BNE_VAL\n    STA $58\n"
                        + step_dly(19, f"p4_9_{region_id}")
                        + "    JMP $0050\n"
                    )

                p4_code = f"""
p4_routine_{region_id}_rom:
.base $0400
ppu_burst_{region_id}:
{p4_body}.pad $0500
.base p4_routine_{region_id}_rom + $100
"""

                # --- 2. $0150-$01EF 无缝刷模式文字微程序 (从 $0400 跳入时已耗 33c，全码率 <= 155B) ---
                if c_base >= 165:
                    p1_body = (
                        build_delay_macro(c_base - 33, f"m1_e0_{region_id}")
                        + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA PLAY_MODE\n    ASL A\n    ASL A\n    ASL A\n    ASL A\n    TAX\n"
                        "    LDA #$22\n    STA $2006\n    LDA #$29\n    STA $2006\n"
                        f"    JSR m_w4_{region_id}\n"
                        f"    JSR m_w4_{region_id}\n"
                        + build_delay_preserve_x(c_base - 140, f"m1_d1_{region_id}")
                        + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA #$22\n    STA $2006\n    LDA #$49\n    STA $2006\n"
                        f"    JSR m_w4_{region_id}\n"
                        f"    JSR m_w4_{region_id}\n"
                        "    LDA PPU_CTRL_VAL\n    STA $2000\n    LDA #$00\n    STA $2005\n    STA $2005\n"
                        "    STA MODE_DIRTY\n"
                        "    LDA NORM_BNE_VAL\n    STA $58\n"
                        + build_delay_macro(c_base - 156, f"m1_d2_{region_id}")
                        + "    JMP $0050\n"
                        + f"m_w4_{region_id}:\n"
                        + ("    LDA $0100, X\n    STA $2007\n    INX\n" * 4)
                        + "    RTS\n"
                    )
                elif c_base >= 55:
                    p1_body = (
                        "    LDA $00\n    LDA $00\n    NOP\n"
                        f"    JSR m1_dly_{region_id}\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA PLAY_MODE\n    ASL A\n    ASL A\n    ASL A\n    ASL A\n    TAX\n"
                        "    LDA #$29\n    STA TEMP_C\n"
                        f"    JSR m1_dly12_{region_id}\n"
                        f"m1_row_{region_id}:\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA #$22\n    STA $2006\n    LDA TEMP_C\n    STA $2006\n"
                        "    LDA #$08\n    STA $01\n"
                        + build_delay_preserve_x(c_base - 29, f"m1_s2_{region_id}")
                        + f"m1_col_{region_id}:\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA $0100, X\n    STA $2007\n    INX\n"
                        + build_delay_preserve_x(c_base - 29, f"m1_s3_{region_id}")
                        + f"    DEC $01\n    BNE m1_col_{region_id}\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    PHA\n    PLA\n    PHA\n    PLA\n    NOP\n    LDA $00\n"
                        f"    JSR m1_dly_{region_id}\n"
                        "    LDA #$49\n    CMP TEMP_C\n    STA TEMP_C\n"
                        f"    BNE m1_row_{region_id}\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA PPU_CTRL_VAL\n    STA $2000\n    LDA #$00\n    STA $2005\n    STA $2005\n"
                        "    STA MODE_DIRTY\n    LDA NORM_BNE_VAL\n    STA $58\n"
                        "    NOP\n"
                        f"    JSR m1_dly_{region_id}\n"
                        "    JMP $0050\n"
                        f"m1_dly12_{region_id}:\n"
                        "    PHA\n    PLA\n    NOP\n    LDA $00\n"
                        f"m1_dly_{region_id}:\n"
                        + build_delay_preserve_x(c_base - 53, f"m1_sub_{region_id}")
                        + "    RTS\n"
                    )
                else:
                    if c_base >= 42:
                        m1_tail = (
                            "    LDA ($51), Y\n    STA $4011\n    INY\n"
                            "    LDA PPU_CTRL_VAL\n    STA $2000\n    LDA #$00\n    STA $2005\n    STA $2005\n"
                            "    STA MODE_DIRTY\n    LDA NORM_BNE_VAL\n    STA $58\n"
                            + build_delay_macro(c_base - 39, f"m1_s6_{region_id}")
                            + "    JMP $0050\n"
                        )
                    else:
                        m1_tail = (
                            "    LDA ($51), Y\n    STA $4011\n    INY\n"
                            "    LDA PPU_CTRL_VAL\n    STA $2000\n    LDA #$00\n    STA $2005\n    STA $2005\n"
                            "    STA MODE_DIRTY\n"
                            + build_delay_macro(c_base - 30, f"m1_s6_{region_id}")
                            + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                            "    LDA NORM_BNE_VAL\n    STA $58\n"
                            + build_delay_macro(c_base - 20, f"m1_s7_{region_id}")
                            + "    JMP $0050\n"
                        )
                    p1_body = (
                        build_delay_macro(c_base - 33, f"m1_e0_{region_id}")
                        + "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA PLAY_MODE\n    ASL A\n    ASL A\n    ASL A\n    ASL A\n    TAX\n"
                        "    LDA #$29\n    STA TEMP_C\n"
                        + build_delay_preserve_x(c_base - 29, f"m1_s1_{region_id}")
                        + f"m1_row_{region_id}:\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA #$22\n    STA $2006\n    LDA TEMP_C\n    STA $2006\n"
                        "    LDA #$08\n    STA $01\n"
                        + build_delay_preserve_x(c_base - 29, f"m1_s2_{region_id}")
                        + f"m1_col_{region_id}:\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        "    LDA $0100, X\n    STA $2007\n    INX\n"
                        + build_delay_preserve_x(c_base - 29, f"m1_s3_{region_id}")
                        + f"    DEC $01\n    BNE m1_col_{region_id}\n"
                        "    LDA ($51), Y\n    STA $4011\n    INY\n"
                        + build_delay_preserve_x(c_base - 21, f"m1_s4_{region_id}")
                        + "    LDA #$49\n    CMP TEMP_C\n    STA TEMP_C\n"
                        f"    BNE m1_row_{region_id}\n"
                        + m1_tail
                    )

                p1_mode_code = f"""
p1_mode_routine_{region_id}_rom:
.base $0150
ppu_mode_burst_{region_id}:
{p1_body}.pad $01F8
.base p1_mode_routine_{region_id}_rom + $A8
"""

                # --- 3. $0200-$02FF 页内极速手柄微步引擎 (全码率 <= 65ms, 0抖动, 含SELECT无缝切模式) ---
                p2_pad_code = f"""
p2_pad_routine_{region_id}_rom:
.base $0200
pad_mid_{region_id}:
{build_delay_macro(c_base - pad_entry_used, f"pm_e0_{region_id}")}    LDA ($51), Y
    STA $4011
    INY
    LDA #$01
    STA $4016
    LSR A
    STA $4016
    LDX #$08
{build_delay_preserve_x(c_base - 25, f"pm_s1_{region_id}")}pm_bitloop_{region_id}:
    LDA ($51), Y
    STA $4011
    INY
    LDA $4016
    LSR A
    ROL TEMP_PAD
{build_delay_preserve_x(c_base - 27, f"pm_s2_{region_id}")}    DEX
    BNE pm_bitloop_{region_id}
    LDA ($51), Y
    STA $4011
    INY
    LDA TEMP_PAD
    AND #$EF
    BNE pm_down_{region_id}
    LDA #$01
    STA PAD_RELEASED
{build_delay_macro(c_base - 25, f"pm_clr_{region_id}")}    JMP $0050
pm_down_{region_id}:
    LDA PAD_RELEASED
    BNE pm_act_{region_id}
{build_delay_macro(c_base - 27, f"pm_hld_{region_id}")}    JMP $0050
pm_act_{region_id}:
    LDA TEMP_PAD
    CMP #$20
    BEQ pm_sel_{region_id}
    JMP pad_exit_now_entry
pm_sel_{region_id}:
{build_delay_macro(c_base - 33, f"pm_s3_{region_id}")}    LDA ($51), Y
    STA $4011
    INY
    INC PLAY_MODE
    LDA PLAY_MODE
    CMP #$05
    BCC pm_mok_{region_id}
    LDA #$00
    STA PLAY_MODE
    BEQ pm_mdone_{region_id}
pm_mok_{region_id}:
    NOP
    NOP
    LDA $00
pm_mdone_{region_id}:
{build_delay_macro(c_base - 31, f"pm_s4_{region_id}")}    LDA ($51), Y
    STA $4011
    INY
    LDA #$01
    STA MODE_DIRTY
    STA SHUFFLE_DIRTY
    LDA #$00
    STA PAD_RELEASED
    LDA POLL_BNE_VAL
    STA $58
{build_delay_macro(c_base - 33, f"pm_s5_{region_id}")}    JMP $0050
.pad $0300
.base p2_pad_routine_{region_id}_rom + $100
"""
                return zp_code + p4_code + p1_mode_code + p2_pad_code

            def build_shared_pages(suffix, shift_1c):
                if not shift_1c:
                    st_pc3 = "    STA $5A"
                    st_pc4 = "    .byte $8D, $5A, $00"
                    pad2 = "    NOP"
                    pad3 = "    LDA $00"
                    pad4 = "    NOP\n    NOP"
                    pad6 = "    LDA $00\n    LDA $00"
                    pad7 = "    PHA\n    PLA"
                    pad8 = "    NOP\n    LDA $00\n    LDA $00"
                    pad9 = "    PHA\n    PLA\n    NOP"
                else:
                    st_pc3 = "    .byte $8D, $5A, $00"
                    st_pc4 = "    STA $5A\n    NOP"
                    pad2 = "    LDA $00"
                    pad3 = "    NOP\n    NOP"
                    pad4 = "    NOP\n    LDA $00"
                    pad6 = "    PHA\n    PLA"
                    pad7 = "    NOP\n    LDA $00\n    LDA $00"
                    pad8 = "    PHA\n    PLA\n    NOP"
                    pad9 = "    PHA\n    PLA\n    LDA $00"

                if low_rate_fast_tmr:
                    p3_tmr_ret = ""
                    p3_tmr_m1 = ""
                else:
                    p3_tmr_ret = f"""tmr_d_ret{suffix}:
    INC $52
    INC TMR_PENDING
    LDA #$07
    STA $5B
    .byte $8C, $5A, $00
    JMP $005F
"""
                    p3_tmr_m1 = f"""tmr_m1_inc{suffix}:
    INC $52
    INC $33
    INC $33
    LDA #<tmr_m1_i2{suffix}
    STA $5A
    JMP $005F
tmr_m1_i2{suffix}:
    INC $52
    INC $34
    INC $34
    LDA #<tmr_arm{suffix}
    STA $5A
    JMP $005F
tmr_arm{suffix}:
    INC $52
    LDA POLL_BNE_VAL
    STA $58
    LDA #<tmr_d_ret{suffix}
    STA $5A
{pad3}
    JMP $005F
"""

                p3_code = f"""
p3_shared{suffix}_rom:
.base $0300
do_big_bank{suffix}:
    STY $5001
    LDA CURRENT_BANK_H
    STA $5000
    LDA #$80
    STA $52
{st_pc3}
    JMP $005F
do_small_bank{suffix}:
    LDA CURRENT_BANK_L
    STA $5001
    LDA #$80
    STA $52
    STA $5A
{pad4}
    JMP $005F
do_end_track{suffix}:
    LDA #$40
    STA LAST_DAC
    LDA #$00
    STA EXIT_REASON
    STA $5000
    STA $5001
    JMP audio_exit_handler
pc_prep1{suffix}:
    INC $52
    INC CURRENT_BANK_L
    BEQ @is_big{suffix}
    LDA #<pc_prep2_sm{suffix}
    STA $5A
{pad2}
    JMP $005F
@is_big{suffix}:
    LDA #<pc_prep2_bg{suffix}
{st_pc4}
    JMP $005F
pc_prep2_sm{suffix}:
    INC $52
    LDA #<pc_prep2b_sm{suffix}
    STA $5A
{pad9}
    JMP $005F
pc_prep2b_sm{suffix}:
    INC $52
    LDA #<do_small_bank{suffix}
    STA NEXT_BANK_FN
    LDA #<pc_prep3{suffix}
    STA $5A
{pad4}
    JMP $005F
pc_prep2_bg{suffix}:
    INC $52
    INC CURRENT_BANK_H
    LDA #<pc_prep2b_bg{suffix}
    STA $5A
{pad4}
    JMP $005F
{p3_tmr_ret}.pad $0380
pc_normal{suffix}:
    INC $52
    LDA #$05
    STA $5B
    LDA #$00
    STA $5A
{pad4}
    JMP $005F
pc_prep2b_bg{suffix}:
    INC $52
    LDA #<do_big_bank{suffix}
    STA NEXT_BANK_FN
    LDA #<pc_prep3{suffix}
    STA $5A
{pad4}
    JMP $005F
pc_prep3{suffix}:
    INC $52
    LDA CURRENT_BANK_L
    CMP TARGET_BANK_L
    BEQ @l_hit{suffix}
    LDA #<pc_arm{suffix}
{st_pc4}
    JMP $005F
@l_hit{suffix}:
    LDA #<pc_chk_h{suffix}
{st_pc3}
    JMP $005F
pc_arm{suffix}:
    INC $52
    LDA NEXT_BANK_FN
    .byte $8D, $5A, $00
{pad7}
    JMP $005F
pc_chk_h{suffix}:
    INC $52
    LDA CURRENT_BANK_H
    CMP TARGET_BANK_H
    BEQ @is_end{suffix}
    LDA NEXT_BANK_FN
{st_pc3}
    JMP $005F
@is_end{suffix}:
    LDA #<do_end_track{suffix}
{st_pc3}
    JMP $005F
{p3_tmr_m1}.pad $0400
.base p3_shared{suffix}_rom + $100
"""

                if low_rate_fast_tmr:
                    p6_code = f"""
p6_shared{suffix}_rom:
.base $0620
tmr_fast1{suffix}:
    INC $52
    CLC
    LDA SEC_FRAC_ACC
    ADC #${pages_per_sec_frac:02X}
    STA SEC_FRAC_ACC
    LDA NEXT_SEC_PAGE
    ADC #${pages_mod64_per_sec:02X}
    CMP #$40
    BCC @nw{suffix}
    SBC #$40
    INC NEXT_SEC_BNK_L
    JMP @aw{suffix}
@nw{suffix}:
    PHA
    PLA
    NOP
@aw{suffix}:
    STA NEXT_SEC_PAGE
    ORA #$80
    STA NEXT_SEC_TRIG
    CLC
    LDA NEXT_SEC_BNK_L
    ADC #${banks_per_sec:02X}
    STA NEXT_SEC_BNK_L
    CLC
    ADC #$01
    STA NEXT_SEC_BNK_P1
    LDA #<tmr_fast2{suffix}
    STA $5A
    PHA
    PLA
    PHA
    PLA
    LDA $00
    JMP $0062
tmr_fast2{suffix}:
    INC $52
    INC DIG_S2
    LDA DIG_S2
    CMP #10
    BNE @d_s2{suffix}
    LDA #$00
    STA DIG_S2
    INC DIG_S1
    LDA DIG_S1
    CMP #6
    BNE @d_s1{suffix}
    LDA #$00
    STA DIG_S1
    INC DIG_M2
    LDA DIG_M2
    CMP #10
    BNE @d_m2{suffix}
    LDA #$00
    STA DIG_M2
    INC DIG_M1
    JMP @d_done{suffix}
@d_s2{suffix}:
    LDX #$08
@l2{suffix}:
    DEX
    BNE @l2{suffix}
    NOP
    JMP @d_done{suffix}
@d_s1{suffix}:
    LDX #$05
@l1{suffix}:
    DEX
    BNE @l1{suffix}
    JMP @d_done{suffix}
@d_m2{suffix}:
    PHA
    PLA
    NOP
    JMP @d_done{suffix}
@d_done{suffix}:
    LDA #<tmr_fast3{suffix}
    STA $5A
    PHA
    PLA
    NOP
    LDA $00
    JMP $0062
tmr_fast3{suffix}:
    INC $52
    LDA DIG_M1
    ASL A
    ADC #$02
    STA $33
    ADC #$01
    STA $34
    LDA DIG_M2
    ASL A
    ADC #$02
    STA $35
    ADC #$01
    STA $36
    LDA DIG_S1
    ASL A
    ADC #$02
    STA $37
    ADC #$01
    STA $38
    LDA DIG_S2
    ASL A
    ADC #$02
    STA $39
    ADC #$01
    STA $3A
    LDA POLL_BNE_VAL
    STA $58
    LDA #$07
    STA $5B
    LDA #$00
    STA $5A
    JMP $0062
.pad $0700
.base p6_shared{suffix}_rom + $E0
"""
                    p7_code = f"""
p7_shared{suffix}_rom:
.base $0700
task_hub{suffix}:
    INC $52
    LDA $52
    CMP WAIT_TARGET
    BCC @not_bank{suffix}
    LDA STOP_FLAG
    BNE @go_end{suffix}
    INC CURRENT_BANK_L
    BNE @sm_bnk{suffix}
    INC CURRENT_BANK_H
    JMP @chk_end{suffix}
@sm_bnk{suffix}:
    PHA
    PLA
@chk_end{suffix}:
    LDA CURRENT_BANK_L
    CMP TARGET_BANK_L
    BNE @do_sw{suffix}
    LDA CURRENT_BANK_H
    CMP TARGET_BANK_H
    BEQ @go_end{suffix}
    JMP @sw_now{suffix}
@do_sw{suffix}:
    PHA
    PLA
    LDA $00
@sw_now{suffix}:
    LDA CURRENT_BANK_H
    STA $5000
    LDA CURRENT_BANK_L
    STA $5001
    LDA #$80
    STA $52
    LDA #$05
    STA $5B
    LDA #$00
    STA $5A
    JMP $0062
@go_end{suffix}:
    JMP do_end_track{suffix}
@not_bank{suffix}:
    CMP HUB_LIMIT
    BCS @tmr_idle1{suffix}
    LDA CURRENT_BANK_L
    CMP NEXT_SEC_BNK_L
    BEQ @chk_pg{suffix}
    CMP NEXT_SEC_BNK_P1
    BEQ @fire_a{suffix}
    LDX #$09
@il1{suffix}:
    DEX
    BNE @il1{suffix}
    LDA $00
    JMP $0062
@tmr_idle1{suffix}:
    LDX #$0B
@il2{suffix}:
    DEX
    BNE @il2{suffix}
    NOP
    LDA $00
    JMP $0062
@chk_pg{suffix}:
    LDA $52
    CMP NEXT_SEC_TRIG
    BCS @fire_b{suffix}
    LDX #$08
@il3{suffix}:
    DEX
    BNE @il3{suffix}
    NOP
    NOP
    JMP $0062
@fire_a{suffix}:
    NOP
    NOP
@fire_b{suffix}:
    LDA #$06
    STA $5B
    LDA #$20
    STA $5A
    LDX #$06
@il4{suffix}:
    DEX
    BNE @il4{suffix}
    LDA $00
    JMP $0062
.pad $0800
.base p7_shared{suffix}_rom + $100
"""
                    p5_tmr_tail = ""
                else:
                    if pages_per_sec_frac == 0:
                        tmr_fire_target = f"tmr_t2_nc{suffix}"
                        p7_tmr_steps = f"""tmr_t2_nc{suffix}:
    INC $52
    CLC
    LDA NEXT_SEC_PAGE
    ADC #${pages_mod64_per_sec:02X}
    STA NEXT_SEC_PAGE
    LDA #<tmr_to_p5{suffix}
    STA $5A
    JMP $005F
"""
                    else:
                        tmr_fire_target = f"tmr_t1{suffix}"
                        p7_tmr_steps = f"""tmr_t1{suffix}:
    INC $52
    CLC
    LDA SEC_FRAC_ACC
    ADC #${pages_per_sec_frac:02X}
    STA SEC_FRAC_ACC
    LDA #<tmr_t1_chk{suffix}
    STA $5A
    JMP $005F
tmr_t1_chk{suffix}:
    INC $52
    .byte $AD, $44, $00
    CMP #${pages_per_sec_frac:02X}
    BCC @t1_cy{suffix}
    LDA #<tmr_t2_nc{suffix}
    .byte $8D, $5A, $00
    JMP $005F
@t1_cy{suffix}:
    LDA #<tmr_t2_cy{suffix}
    STA $5A
    JMP $005F
tmr_t2_nc{suffix}:
    INC $52
    CLC
    LDA NEXT_SEC_PAGE
    ADC #${pages_mod64_per_sec:02X}
    STA NEXT_SEC_PAGE
    LDA #<tmr_to_p5{suffix}
    STA $5A
    JMP $005F
tmr_t2_cy{suffix}:
    INC $52
    SEC
    LDA NEXT_SEC_PAGE
    ADC #${pages_mod64_per_sec:02X}
    STA NEXT_SEC_PAGE
    LDA #<tmr_to_p5{suffix}
    STA $5A
    JMP $005F
"""
                    p6_code = f"""
p6_shared{suffix}_rom:
.base $0620
tmr_s2_chk{suffix}:
    INC $52
    LDA $39
    CMP #$14
    BEQ @s2_ov{suffix}
    LDA #<tmr_s2_inc{suffix}
    BNE @s2_go{suffix}
@s2_ov{suffix}:
    LDA #<tmr_s2_rst{suffix}
    NOP
@s2_go{suffix}:
    STA $5A
    JMP $005F
tmr_s2_rst{suffix}:
    INC $52
    LDA #$02
    STA $39
    LDA #$03
    STA $3A
    LDA #<tmr_s1_chk{suffix}
    STA $5A
    JMP $005F
tmr_s2_inc{suffix}:
    INC $52
    INC $39
    INC $39
    LDA #<tmr_s2_i2{suffix}
    STA $5A
    JMP $005F
tmr_s2_i2{suffix}:
    INC $52
    INC $3A
    INC $3A
    LDA #<tmr_to_arm{suffix}
    STA $5A
    JMP $005F
tmr_s1_chk{suffix}:
    INC $52
    LDA $37
    CMP #$0C
    BEQ @s1_ov{suffix}
    LDA #<tmr_s1_inc{suffix}
    BNE @s1_go{suffix}
@s1_ov{suffix}:
    LDA #<tmr_s1_rst{suffix}
    NOP
@s1_go{suffix}:
    STA $5A
    JMP $005F
tmr_s1_rst{suffix}:
    INC $52
    LDA #$02
    STA $37
    LDA #$03
    STA $38
    LDA #<tmr_m2_chk{suffix}
    STA $5A
    JMP $005F
tmr_s1_inc{suffix}:
    INC $52
    INC $37
    INC $37
    LDA #<tmr_s1_i2{suffix}
    STA $5A
    JMP $005F
tmr_s1_i2{suffix}:
    INC $52
    INC $38
    INC $38
    LDA #<tmr_to_arm{suffix}
    STA $5A
    JMP $005F
tmr_m2_chk{suffix}:
    INC $52
    LDA $35
    CMP #$14
    BEQ @m2_ov{suffix}
    LDA #<tmr_m2_inc{suffix}
    BNE @m2_go{suffix}
@m2_ov{suffix}:
    LDA #<tmr_m2_rst{suffix}
    NOP
@m2_go{suffix}:
    STA $5A
    JMP $005F
tmr_m2_rst{suffix}:
    INC $52
    LDA #$02
    STA $35
    LDA #$03
    STA $36
    LDA #<tmr_to_m1{suffix}
    STA $5A
    JMP $005F
tmr_m2_inc{suffix}:
    INC $52
    INC $35
    INC $35
    LDA #<tmr_m2_i2{suffix}
    STA $5A
    JMP $005F
tmr_m2_i2{suffix}:
    INC $52
    INC $36
    INC $36
    LDA #<tmr_to_arm{suffix}
    STA $5A
    JMP $005F
tmr_to_m1{suffix}:
    INC $52
    LDA #$03
    STA $5B
    LDA #<tmr_m1_inc{suffix}
    STA $5A
{pad4}
    JMP $005F
tmr_to_arm{suffix}:
    INC $52
    LDA #$03
    STA $5B
    LDA #<tmr_arm{suffix}
    STA $5A
{pad4}
    JMP $005F
.pad $0700
.base p6_shared{suffix}_rom + $E0
"""
                    p7_code = f"""
p7_shared{suffix}_rom:
.base $0700
task_hub{suffix}:
    INC $52
    LDA $52
    CMP HUB_LIMIT
    BCS @go_wait{suffix}
    LDA #<tmr_pend_chk{suffix}
{st_pc4}
    JMP $005F
@go_wait{suffix}:
    LDA #<wait_b9{suffix}
{st_pc3}
    JMP $005F
wait_b9{suffix}:
    INC $52
    LDA $52
    CMP WAIT_TARGET
    BCS @go_chk{suffix}
{pad6}
    JMP $005F
@go_chk{suffix}:
    LDA #<to_p3_chk{suffix}
{st_pc3}
    JMP $005F
to_p3_chk{suffix}:
    INC $52
    LDA STOP_FLAG
    BNE @stop_now{suffix}
    LDA #<to_p3_step{suffix}
{st_pc3}
{pad4}
    JMP $005F
@stop_now{suffix}:
    JMP do_end_track{suffix}
to_p3_step{suffix}:
    INC $52
    LDA #$03
    STA $5B
    LDA #<pc_prep1{suffix}
    STA $5A
{pad4}
    JMP $005F
tmr_pend_chk{suffix}:
    INC $52
    LDA TMR_PENDING
    BNE @go_p2{suffix}
    LDA #<tmr_chk1{suffix}
    BNE @pc_go{suffix}
@go_p2{suffix}:
    LDA #<{tmr_fire_target}
    NOP
@pc_go{suffix}:
{st_pc4}
    JMP $005F
tmr_chk1{suffix}:
    INC $52
    LDA CURRENT_BANK_L
    CMP NEXT_SEC_BNK_L
    BEQ @bnk_eq{suffix}
    LDA #<tmr_chk1b{suffix}
{st_pc4}
    JMP $005F
@bnk_eq{suffix}:
    LDA #<tmr_chk2{suffix}
{st_pc3}
    JMP $005F
tmr_chk1b{suffix}:
    INC $52
    LDA CURRENT_BANK_L
    CMP NEXT_SEC_BNK_P1
    BEQ tmr_sec_fire{suffix}
    BNE tmr_ret_hub{suffix}
tmr_chk2{suffix}:
    INC $52
    LDA $52
    CMP NEXT_SEC_TRIG
    BCS tmr_sec_fire{suffix}
    BCC tmr_ret_hub{suffix}
tmr_ret_hub{suffix}:
    STY $5A
    JMP $005F
tmr_sec_fire{suffix}:
    LDA #<tmr_to_p6{suffix}
{st_pc3}
    JMP $005F
tmr_to_p6{suffix}:
    INC $52
    LDA #$06
    STA $5B
    LDA #$20
    STA $5A
{pad4}
    JMP $005F
{p7_tmr_steps}tmr_to_p5{suffix}:
    INC $52
    LDA #$05
    STA $5B
    LDA #<tmr_t3{suffix}
    STA $5A
{pad4}
    JMP $005F
.pad $0800
.base p7_shared{suffix}_rom + $100
"""
                    if banks_per_sec == 0:
                        tmr_t4_target = f"tmr_t4b{suffix}"
                        tmr_t4_asm = ""
                    elif banks_per_sec == 1:
                        tmr_t4_target = f"tmr_t4{suffix}"
                        tmr_t4_asm = f"""tmr_t4{suffix}:
    INC $52
    INC NEXT_SEC_BNK_L
    LDA #<tmr_t4b{suffix}
    STA $5A
    NOP
    NOP
    JMP $005F
"""
                    else:
                        tmr_t4_target = f"tmr_t4{suffix}"
                        tmr_t4_asm = f"""tmr_t4{suffix}:
    INC $52
    INC NEXT_SEC_BNK_L
    INC NEXT_SEC_BNK_L
    LDA #<tmr_t4b{suffix}
    STA $5A
    JMP $005F
"""
                    p5_tmr_tail = f"""
tmr_t3{suffix}:
    INC $52
    LDA NEXT_SEC_PAGE
    CMP #$40
    BCS @t3_w{suffix}
    LDA #<{tmr_t4_target}
    BNE @t3_go{suffix}
@t3_w{suffix}:
    LDA #<tmr_t3b{suffix}
    NOP
@t3_go{suffix}:
    STA $5A
    JMP $005F
tmr_t3b{suffix}:
    INC $52
    SEC
    LDA NEXT_SEC_PAGE
    SBC #$40
    STA NEXT_SEC_PAGE
    LDA #<tmr_t3c{suffix}
    STA $5A
    JMP $005F
tmr_t3c{suffix}:
    INC $52
    INC NEXT_SEC_BNK_L
    LDA #<{tmr_t4_target}
    STA $5A
    NOP
    NOP
    JMP $005F
{tmr_t4_asm}tmr_t4b{suffix}:
    INC $52
    LDX NEXT_SEC_BNK_L
    INX
    STX NEXT_SEC_BNK_P1
    LDA #<tmr_t5{suffix}
    .byte $8D, $5A, $00
    JMP $005F
tmr_t5{suffix}:
    INC $52
    LDA NEXT_SEC_PAGE
    ORA #$80
    STA NEXT_SEC_TRIG
    LDA #<tmr_p2_done{suffix}
    .byte $8D, $5A, $00
    JMP $005F
tmr_p2_done{suffix}:
    INC $52
    STY TMR_PENDING
    LDA #$07
    STA $5B
    STY $5A
{pad3}
    JMP $005F
"""

                p5_bank_code = f"""
p5_bank_chk{suffix}_rom:
.base $0500
bank_chk_l{suffix}:
    INC $52
    LDA CURRENT_BANK_L
    CMP LAST_BANK_L
    BEQ @chk_h{suffix}
    LDA #<bank_ret{suffix}
    BNE @bcl_go{suffix}
@chk_h{suffix}:
    LDA #<bank_chk_h{suffix}
    NOP
@bcl_go{suffix}:
    STA $5A
    JMP $005F
bank_chk_h{suffix}:
    INC $52
    LDA CURRENT_BANK_H
    CMP LAST_BANK_H
    BEQ @arm_stop{suffix}
    LDA #<bank_ret{suffix}
    BNE @bch_go{suffix}
@arm_stop{suffix}:
    LDA #<bank_s1{suffix}
    NOP
@bch_go{suffix}:
    STA $5A
    JMP $005F
bank_s1{suffix}:
    INC $52
    LDA TARGET_END_PAGE
    STA WAIT_TARGET
    LDA #<bank_s2{suffix}
    STA $5A
{pad3}
    JMP $005F
bank_s2{suffix}:
    INC $52
    LDA TARGET_END_HUB
    STA HUB_LIMIT
    LDA #<bank_s3{suffix}
    STA $5A
{pad2}
    JMP $005F
bank_s3{suffix}:
    INC $52
    LDA TARGET_END_FLG
    STA STOP_FLAG
    LDA #<bank_ret{suffix}
    STA $5A
{pad2}
    JMP $005F
bank_ret{suffix}:
    INC $52
    LDA #$07
    STA $5B
    LDA #$00
    STA $5A
{pad4}
    JMP $005F
{p5_tmr_tail}.pad $05D0
.base p5_bank_chk{suffix}_rom + $D0
"""
                return p3_code + p7_code + p6_code + p5_bank_code

            multi_engines = ""
            multi_engines += build_region_pack("ntsc", c_ntsc, dda_ntsc)
            multi_engines += build_region_pack("pal", c_pal, dda_pal)
            multi_engines += build_region_pack("dendy", c_dendy, dda_dendy)
            multi_engines += build_shared_pages("", False)
            if pal_shift_1c:
                multi_engines += build_shared_pages("_s1", True)

            log("[*] 正在汇编并注入核心引擎...")
            subprocess.run([self.asm6f_path, "m342_7bpcm_multi_init.asm", "init_bank.bin"], cwd=self.src_dir, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
            with open(os.path.join(self.src_dir, "init_bank.bin"), "rb") as f: init_bin_data = f.read().ljust(16384, b'\x00')[-16384:]

            with open(os.path.join(self.src_dir, "m342_7bpcm_multi_main.asm"), "r", encoding="utf-8") as f: asm_code = f.read()

            asm_code = asm_code.replace("{MULTI_REGION_ENGINES}", multi_engines)
            asm_code = asm_code.replace("{PAL_SHIFT_1C}", "$01" if pal_shift_1c else "$00")
            asm_code = asm_code.replace("{DEFAULT_HUB_LIMIT}", default_hub_limit)
            asm_code = asm_code.replace("{FULL_BANK_WAIT_TARGET}", full_bank_wait_target)
            asm_code = asm_code.replace("{END_HUB_MARGIN}", end_hub_margin)
            asm_code = asm_code.replace("{BOOT_NAMETABLE_DATA}", build_boot_nametable_asm())
            asm_code = asm_code.replace("{PAGES_PER_SEC_INT}", f"${pages_per_sec_int:02X}")
            asm_code = asm_code.replace("{PAGES_PER_SEC_FRAC}", f"${pages_per_sec_frac:02X}")
            asm_code = asm_code.replace("{BANKS_PER_SEC}", f"${banks_per_sec:02X}")
            asm_code = asm_code.replace("{PAGES_MOD64_PER_SEC}", f"${pages_mod64_per_sec:02X}")
            asm_code = asm_code.replace("{TOC_START_L}", self.format_toc(toc_starts_l)).replace("{TOC_START_H}", self.format_toc(toc_starts_h))
            asm_code = asm_code.replace("{TOC_END_L}", self.format_toc(toc_ends_l)).replace("{TOC_END_H}", self.format_toc(toc_ends_h))
            asm_code = asm_code.replace("{TOC_END_PAGE}", self.format_toc(toc_end_pages))
            asm_code = asm_code.replace("{TRACK_COUNT}", f"${track_count:02X}").replace("{TRACK_COUNT_MINUS_1}", f"${(max(0, track_count - 1)):02X}")
            asm_code = asm_code.replace("{TRACK_PTRS_L}", "track_time_m:\n    .byte " + ",".join(track_mins))
            asm_code = asm_code.replace("{TRACK_PTRS_H}", "track_time_s:\n    .byte " + ",".join(track_secs))
            asm_code = asm_code.replace("{TRACK_TOT_SEC_L}", "track_tot_sec_l:\n    .byte " + ",".join(track_tot_l))
            asm_code = asm_code.replace("{TRACK_TOT_SEC_H}", "track_tot_sec_h:\n    .byte " + ",".join(track_tot_h))

            temp_main = "temp_m342_7bpcm_multi_main.asm"
            temp_main_path = os.path.join(self.src_dir, temp_main)
            with open(temp_main_path, "w", encoding="utf-8") as f: f.write(asm_code)

            main_bin_path = os.path.join(self.src_dir, "main_bank.bin")
            res_main = subprocess.run([self.asm6f_path, temp_main, "main_bank.bin"], cwd=self.src_dir, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)

            if not os.path.exists(main_bin_path):
                err_dump = res_main.stderr.strip() + "\n" + res_main.stdout.strip()
                raise Exception(f"底层 ASM6 汇编器抛出严重语法错误（未生成文件）！\n【ASM输出详情】:\n{err_dump}")

            with open(main_bin_path, "rb") as f: main_bin_data = f.read().ljust(16384, b'\x00')[-16384:]

            log("[*] 正在拼装最终 ROM 文件...")
            prg_lsb, prg_msb = self.get_prg_header_bytes(final_target_banks)
            final_rom = bytearray([0x4E, 0x45, 0x53, 0x1A, prg_lsb, 0x00, 0x60, 0x58, 0x01, prg_msb, 0x00, 0x07, 0x00, 0x00, 0x00, 0x00])
            final_rom.extend(main_bin_data)
            final_rom.extend(b'\x00' * (6 * 16384))
            final_rom.extend(init_bin_data)
            final_rom.extend(combined_pcm)

            align_label = "卡带" if align_flag else "模拟器"
            final_out = os.path.join(self.base_dir, f"ALBUM_M342_{track_count}T_{sample_rate}Hz_{align_label}.nes")
            with open(final_out, "wb") as f: f.write(final_rom)

            log(f"✅ 生成完毕！实际打包 {track_count} 首，已保存为: {os.path.basename(final_out)}", "success")
            self.root.after(0, lambda: messagebox.showinfo("成功", f"打包完毕！\n保存为：{os.path.basename(final_out)}"))
        except Exception as e:
            err_msg = str(e)
            log(f"❌ 编译失败: {err_msg}", "error")
            self.root.after(0, lambda msg=err_msg: messagebox.showerror("汇编引擎编译崩溃", msg))
        finally:
            if auto_clean:
                for f_name in ["temp_m342_7bpcm_multi_main.asm", "init_bank.bin", "main_bank.bin", "boot_font.chr", "main_font.chr"]:
                    p = os.path.join(self.src_dir, f_name)
                    if os.path.exists(p): os.remove(p)
            self.root.after(0, lambda: self.compile_btn.config(state="normal", text="一键打包数字专辑"))


if __name__ == "__main__":
    root = tk.Tk()
    app = NESAlbumCompilerGUI(root)
    root.mainloop()