#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 编译命令: pyinstaller --noconsole --onefile --name "FC多曲目M268(COOLBOY)PCM极速编译工具" "FC多曲目M268(COOLBOY)PCM极速编译工具.py"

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
    """自动生成开机【操作说明】页面的 1024 字节 Nametable 汇编数据"""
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


MAIN_NAMETABLE_ASM = """    .dsb 96, $00

    ; Row 3: M268 7BIT PCM 音频播放器
    .dsb 4, $00
    .byte $2E,$06,$0E,$12, $00, $10,$28,$34,$2A, $00, $30,$32,$2E, $00, $90,$91, $94,$95, $64,$65, $68,$69, $98,$99
    .dsb 4, $00

    ; Row 4
    .dsb 4, $00
    .byte $2F,$07,$0F,$13, $00, $11,$29,$35,$2B, $00, $31,$33,$2F, $00, $92,$93, $96,$97, $66,$67, $6A,$6B, $9A,$9B
    .dsb 4, $00

    ; Row 5: 横线
    .byte $00
    .dsb 30, $37
    .byte $00

    ; Row 6
    .dsb 32, $00

    ; Row 7: 歌手:
    .dsb 3, $00
    .byte $38,$39, $3C,$3D, $16, $00
    .byte $A8,$A9,$AA,$AB,$AC,$AD,$AE,$AF,$B0,$B1,$B2,$B3,$B4,$B5,$B6,$B7,$B8,$B9,$BA,$BB
    .dsb 3, $00

    ; Row 8
    .dsb 3, $00
    .byte $3A,$3B, $3E,$3F, $17, $00
    .byte $BC,$BD,$BE,$BF,$C0,$C1,$C2,$C3,$C4,$C5,$C6,$C7,$C8,$C9,$CA,$CB,$CC,$CD,$CE,$CF
    .dsb 3, $00

    ; Row 9: 歌名:
    .dsb 3, $00
    .byte $38,$39, $40,$41, $16, $00
    .byte $D0,$D1,$D2,$D3,$D4,$D5,$D6,$D7,$D8,$D9,$DA,$DB,$DC,$DD,$DE,$DF,$E0,$E1,$E2,$E3
    .dsb 3, $00

    ; Row 10
    .dsb 3, $00
    .byte $3A,$3B, $42,$43, $17, $00
    .byte $E4,$E5,$E6,$E7,$E8,$E9,$EA,$EB,$EC,$ED,$EE,$EF,$F0,$F1,$F2,$F3,$F4,$F5,$F6,$F7
    .dsb 3, $00

    ; Row 11: 时间: 00:00 / 00:00
    .dsb 3, $00
    .byte $44,$45, $48,$49, $16, $00
    .byte $02,$02, $16, $02,$02, $00, $18, $00, $02,$02, $16, $02,$02
    .dsb 10, $00

    ; Row 12
    .dsb 3, $00
    .byte $46,$47, $4A,$4B, $17, $00
    .byte $03,$03, $17, $03,$03, $00, $19, $00, $03,$03, $17, $03,$03
    .dsb 10, $00

    ; Row 13: 曲目:
    .dsb 3, $00
    .byte $4C,$4D, $50,$51, $16, $00
    .byte $02,$04, $00, $18, $00, $02,$04
    .dsb 16, $00

    ; Row 14
    .dsb 3, $00
    .byte $4E,$4F, $52,$53, $17, $00
    .byte $03,$05, $00, $19, $00, $03,$05
    .dsb 16, $00

    ; Row 15: 状态:
    .dsb 3, $00
    .byte $54,$55, $58,$59, $16, $00
    .dsb 23, $00

    ; Row 16
    .dsb 3, $00
    .byte $56,$57, $5A,$5B, $17, $00
    .dsb 23, $00

    ; Row 17: 模式:
    .dsb 3, $00
    .byte $5C,$5D, $60,$61, $16, $00
    .dsb 23, $00

    ; Row 18
    .dsb 3, $00
    .byte $5E,$5F, $62,$63, $17, $00
    .dsb 23, $00

    ; Row 19 - 22
    .dsb 128, $00

    ; Row 23: [+]切歌 [A]播放 [B]停止
    .dsb 2, $00
    .byte $1A,$1C,$1E, $A0,$A1, $38,$39
    .dsb 3, $00
    .byte $1A,$26,$1E, $64,$65, $68,$69
    .dsb 3, $00
    .byte $1A,$28,$1E, $74,$75, $78,$79
    .dsb 3, $00

    ; Row 24
    .dsb 2, $00
    .byte $1B,$1D,$1F, $A2,$A3, $3A,$3B
    .dsb 3, $00
    .byte $1B,$27,$1F, $66,$67, $6A,$6B
    .dsb 3, $00
    .byte $1B,$29,$1F, $76,$77, $7A,$7B
    .dsb 3, $00

    ; Row 25: [SELECT]播放模式
    .dsb 8, $00
    .byte $1A, $20, $22, $24, $22, $32, $2A, $1E, $64,$65, $68,$69, $5C,$5D, $60,$61
    .dsb 8, $00

    ; Row 26
    .dsb 8, $00
    .byte $1B, $21, $23, $25, $23, $33, $2B, $1F, $66,$67, $6A,$6B, $5E,$5F, $62,$63
    .dsb 8, $00

    ; Row 27 - 29 + Attribute Table
    .dsb 96, $00
    .dsb 64, $00
"""


class M268AlbumCompilerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("FC多曲目M268极速编译工具 - 全功能无爆音版")
        self.root.minsize(920, 650)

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
        self.MAX_TRACKS = 16

        self.m268_block_map = {
            "M268_7BPCM_7.5MB": 15,
            "M268_7BPCM_8MB": 16,
            "M268_7BPCM_16MB": 32,
            "M268_7BPCM_32MB": 64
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

    def set_ui_state(self, state):
        self.btn_add.config(state=state)
        self.btn_remove.config(state=state)
        self.btn_up.config(state=state)
        self.btn_down.config(state=state)
        self.btn_clear.config(state=state)
        self.btn_save_edit.config(state=state)
        self.est_btn.config(state=state)

        combo_state = "readonly" if state == "normal" else "disabled"
        self.rom_combo.config(state=combo_state)
        self.bitrate_combo.config(state=combo_state)
        self.channel_combo.config(state=combo_state)

        if state == "normal":
            self.compile_btn.config(state="normal", text="一键打包 M268 专辑")
        else:
            self.compile_btn.config(state="disabled", text="正在打包中...")

    def create_widgets(self):
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=15)

        title_label = ttk.Label(main_frame, text="FC M268 专辑制作工具 (全功能无爆音版)", style="Title.TLabel")
        title_label.pack(pady=(0, 15))

        list_outer_frame = ttk.LabelFrame(main_frame, text=f"播放列表 (最多 {self.MAX_TRACKS} 首)", padding="10")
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

        self.btn_add = ttk.Button(btn_frame, text="添加曲目...", command=self.add_track)
        self.btn_add.pack(fill=tk.X, pady=2)

        self.btn_remove = ttk.Button(btn_frame, text="移除选中", command=self.remove_track)
        self.btn_remove.pack(fill=tk.X, pady=2)

        self.btn_up = ttk.Button(btn_frame, text="上移", command=lambda: self.move_track(-1))
        self.btn_up.pack(fill=tk.X, pady=2)

        self.btn_down = ttk.Button(btn_frame, text="下移", command=lambda: self.move_track(1))
        self.btn_down.pack(fill=tk.X, pady=2)

        self.btn_clear = ttk.Button(btn_frame, text="清空列表", command=self.clear_tracks)
        self.btn_clear.pack(fill=tk.X, pady=2)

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

        self.btn_save_edit = ttk.Button(edit_frame, text="保存修改", command=self.save_track_edit)
        self.btn_save_edit.pack(pady=(10, 0))

        param_frame = ttk.LabelFrame(main_frame, text="全局编码参数 (M268 63+1 架构)", padding="10")
        param_frame.pack(fill=tk.X, pady=(0, 10))

        ttk.Label(param_frame, text="物理容量:").pack(side=tk.LEFT)
        self.rom_type_var = tk.StringVar(value="M268_7BPCM_7.5MB")
        rom_options = list(self.m268_block_map.keys())
        self.rom_combo = ttk.Combobox(param_frame, textvariable=self.rom_type_var, values=rom_options, width=18, state="readonly")
        self.rom_combo.pack(side=tk.LEFT, padx=(5, 10))

        ttk.Label(param_frame, text="硬件采样率:").pack(side=tk.LEFT)
        self.bitrate_var = tk.StringVar(value=PCM_FREQS[28])
        self.bitrate_combo = ttk.Combobox(param_frame, textvariable=self.bitrate_var, values=PCM_FREQS, width=8, state="readonly")
        self.bitrate_combo.pack(side=tk.LEFT, padx=(5, 2))
        ttk.Label(param_frame, text="Hz").pack(side=tk.LEFT, padx=(0, 15))

        ttk.Label(param_frame, text="声道模式:").pack(side=tk.LEFT)
        self.channel_mode_var = tk.StringVar(value="复合单声道")
        self.channel_combo = ttk.Combobox(param_frame, textvariable=self.channel_mode_var, values=["复合单声道", "仅左声道", "仅右声道"], width=12, state="readonly")
        self.channel_combo.pack(side=tk.LEFT, padx=(5, 15))

        action_frame = ttk.Frame(main_frame)
        action_frame.pack(fill=tk.X, pady=(0, 5))

        self.align_rom_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(action_frame, text="强制对齐容量并填充静音", variable=self.align_rom_var).pack(side=tk.LEFT)

        self.auto_clean_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(action_frame, text="清理临时文件", variable=self.auto_clean_var).pack(side=tk.LEFT, padx=(15, 0))

        self.compile_btn = ttk.Button(action_frame, text="一键打包 M268 专辑", command=self.start_compilation, width=20)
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
        if not os.path.exists(self.src_dir): self.log_message("❌ 未找到 src 文件夹！", "error")
        if not os.path.exists(self.ffmpeg_path): self.log_message("❌ 未找到 FFmpeg！", "error")
        if not os.path.exists(self.asm6f_path): self.log_message("❌ 未找到 ASM6f！", "error")
        if not os.path.exists(os.path.join(self.src_dir, "font.otf")): self.log_message("❌ 未找到 font.otf！", "error")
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
            messagebox.showinfo("提示", "请单选后操作。")

    def add_track(self):
        if len(self.tracks) >= self.MAX_TRACKS:
            messagebox.showwarning("限制", f"最多支持添加 {self.MAX_TRACKS} 首曲目！")
            return
        files = filedialog.askopenfilenames(title="选择音频文件", filetypes=[("音频", "*.mp3 *.wav *.flac *.m4a *.ogg")])
        for f in files:
            if len(self.tracks) < self.MAX_TRACKS:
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

    def calc_required_blocks(self):
        sample_rate = int(self.bitrate_var.get())
        total_audio_banks = 2  # Inner 0 = 字库 Bank, Inner 1 = 引擎资源 Bank
        for t in self.tracks:
            bytes_needed = int(t['duration'] * sample_rate) + 1280
            banks_needed = math.ceil(bytes_needed / 8192)
            total_audio_banks += banks_needed
        return math.ceil(total_audio_banks / 63)

    def show_estimation(self):
        if not self.tracks:
            messagebox.showinfo("估算结果", "播放列表为空！")
            return

        rom_type = self.rom_type_var.get()
        max_blocks = self.m268_block_map[rom_type]
        required_blocks = self.calc_required_blocks()
        est_mb = required_blocks * 0.5
        max_mb = max_blocks * 0.5

        if required_blocks > max_blocks:
            messagebox.showwarning("估算结果", f"⚠️ 警告：容量超限！\n\n预计外层块: {required_blocks} / 上限 {max_blocks}\n预计总占用: {est_mb:.2f} MB / 上限 {max_mb:.2f} MB\n末尾曲目将被截断。")
        else:
            messagebox.showinfo("估算结果", f"✅ 容量充足！\n\n预计外层块: {required_blocks} / 上限 {max_blocks}\n预计总占用: {est_mb:.2f} MB / 上限 {max_mb:.2f} MB")

    def start_compilation(self):
        if not self.tracks:
            messagebox.showerror("错误", "列表为空！")
            return

        rom_type = self.rom_type_var.get()
        max_blocks = self.m268_block_map[rom_type]
        required_blocks = self.calc_required_blocks()

        if required_blocks > max_blocks:
            if not messagebox.askyesno("容量超限", f"预计外层块 {required_blocks} 超过上限 {max_blocks}，末尾曲目将被截断。是否继续？"):
                return

        self.set_ui_state("disabled")
        threading.Thread(target=self.do_compilation, daemon=True).start()

    def build_resource_bank_asm(self, sample_rate):
        """生成 M268 8KB 资源初始化 Bank (Outer 0 Inner 1, .base $8000)"""
        pages_per_sec_int = sample_rate // 256
        pages_per_sec_frac = sample_rate % 256
        banks_per_sec = pages_per_sec_int // 32
        pages_mod32_per_sec = pages_per_sec_int % 32
        low_rate_2x_pad = (sample_rate <= 8500)
        low_rate_fast_tmr = (sample_rate <= 14500)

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

        def build_region_pack(region_id, c_base, dda_step):
            R = region_id.upper()
            is_ntsc = (region_id == "ntsc")
            rem_40 = max(0, c_base - 43)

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
                # 低码率 (<= 14500Hz): $005F 为 40c 标准入口，$0062 为 105c 单页瞬切/3页计时入口
                common_zp_entry = (
                    f"    JMP common_dly40_{region_id}\n"
                    f"    JMP common_dly105_{region_id}\n"
                    f"common_dly40_{region_id}:\n"
                    + build_delay_macro(c_base - 40, f"dly40_{region_id}")
                    + "    JMP $0050\n"
                    f"common_dly105_{region_id}:\n"
                    + build_delay_macro(c_base - 105, f"dly105_{region_id}")
                    + "    JMP $0050\n"
                )
            else:
                # 高码率 (> 14500Hz): $005F 为 40c 跨页入口，$0062 为 48c 大Bank切换对齐入口
                rem_48 = max(0, c_base - 48)
                common_zp_entry = (
                    f"    JMP common_dly40_{region_id}\n"
                    f"    JMP common_dly48_{region_id}\n"
                    f"common_dly40_{region_id}:\n"
                    + build_delay_macro(rem_40, f"dly40_{region_id}")
                    + "    JMP $0050\n"
                    f"common_dly48_{region_id}:\n"
                    + build_delay_macro(rem_48, f"dly48_{region_id}")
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

            # --- 2. $0150-$01EF 无缝刷模式文字微程序 ---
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
                    "    LDA #$04\n    STA $01\n"
                    f"    JSR m1_dly12_{region_id}\n"
                    f"m1_col_{region_id}:\n"
                    "    LDA ($51), Y\n    STA $4011\n    INY\n"
                    "    LDA $0100, X\n    STA $2007\n    INX\n"
                    "    LDA $0100, X\n    STA $2007\n    INX\n"
                    "    NOP\n"
                    f"    JSR m1_dly_{region_id}\n"
                    f"    DEC $01\n    BNE m1_col_{region_id}\n"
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
{p1_body}.pad $01F0
.base p1_mode_routine_{region_id}_rom + $A0
"""

            # --- 3. $0200-$02FF 页内极速手柄微步引擎 ---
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

        # === M268 8KB (32页 $80..$9F) 共享流水线 ($0300, $0700, $0620, $0500) ===
        p3_code = """
p3_shared_rom:
.base $0300
do_big_bank:
    STY $8001
bb6000:
    LDA #$00
    STA $6000
bb6001:
    LDA #$00
    STA $6001
    LDA #$80
    STA $52
    STA $5A
    JMP $0062
do_small_bank:
    LDA CURRENT_BANK_L
    STA $8001
    LDA #$80
    STA $52
    STA $5A
    NOP
    NOP
    JMP $005F
pc_prep1a:
    INC $52
    INC CURRENT_BANK_L
    LDA #<pc_prep1b
    STA $5A
    NOP
    NOP
    JMP $005F
pc_prep1b:
    INC $52
    LDA CURRENT_BANK_L
    CMP #63
    BEQ @is_big
    LDA #<pc_sm_wait
    STA $5A
    NOP
    JMP $005F
@is_big:
    LDA #<pc_prep2_bg
    .byte $8D, $5A, $00
    JMP $005F
pc_prep2_bg:
    INC $52
    STY CURRENT_BANK_L
    INC CURRENT_BANK_H
    LDA #<pc_prep2a_bg
    .byte $8D, $5A, $00
    JMP $005F
pc_prep2a_bg:
    INC $52
    LDX CURRENT_BANK_H
    LDA Table6001_ROM, X
    STA bb6001+1
    LDA #<pc_prep2b_bg
    STA $5A
    JMP $005F
pc_prep2b_bg:
    INC $52
    LDX CURRENT_BANK_H
    LDA Table6000_ROM, X
    STA bb6000+1
    LDA #<pc_prep2c_bg
    STA $5A
    JMP $005F
.pad $0380
pc_normal:
    INC $52
    LDA #$05
    STA $5B
    LDA #$00
    STA $5A
    NOP
    NOP
    JMP $005F
pc_sm_wait:
    INC $52
    LDA $52
    CMP #$9D
    BEQ @go_p3
    LDA #<do_small_bank
    STA NEXT_BANK_FN
    NOP
    JMP $005F
@go_p3:
    LDA #<pc_prep3
    .byte $8D, $5A, $00
    JMP $005F
do_end_track:
    LDA #$40
    STA LAST_DAC
    LDA #$00
    STA EXIT_REASON
    JMP audio_exit_handler
pc_prep2c_bg:
    INC $52
    LDA #<do_big_bank
    STA NEXT_BANK_FN
    LDA #<pc_prep3
    STA $5A
    NOP
    NOP
    JMP $005F
pc_prep3:
    INC $52
    LDA CURRENT_BANK_L
    CMP TARGET_BANK_L
    BEQ @l_hit
    LDA #<pc_arm
    .byte $8D, $5A, $00
    JMP $005F
@l_hit:
    LDA #<pc_chk_h
    STA $5A
    JMP $005F
pc_arm:
    INC $52
    LDA NEXT_BANK_FN
    STA $5A
    NOP
    LDA $00
    LDA $00
    JMP $005F
pc_chk_h:
    INC $52
    LDA CURRENT_BANK_H
    CMP TARGET_BANK_H
    BEQ @is_end
    LDA NEXT_BANK_FN
    STA $5A
    JMP $005F
@is_end:
    LDA #<do_end_track
    STA $5A
    JMP $005F
.pad $0400
.base p3_shared_rom + $100
"""

        if low_rate_fast_tmr:
            p7_code = """
p7_shared_rom:
.base $0700
task_hub:
    INC $52
    LDA $52
    CMP WAIT_TARGET
    BCC @not_bank
    LDA STOP_FLAG
    BNE @go_end
    INC CURRENT_BANK_L
    LDA CURRENT_BANK_L
    CMP #63
    BNE @sm_chk
    STY CURRENT_BANK_L
    INC CURRENT_BANK_H
    LDX CURRENT_BANK_H
    CPX TARGET_BANK_H
    BNE @bg_sw
    LDA TARGET_BANK_L
    BEQ @go_end
    BNE @bg_sw2
@bg_sw:
    NOP
    LDA $00
@bg_sw2:
    LDA Table6000_ROM, X
    STA $6000
    LDA Table6001_ROM, X
    STA $6001
    STY $8001
    JMP @bnk_done
@sm_chk:
    CMP TARGET_BANK_L
    BNE @sm_sw
    LDA CURRENT_BANK_H
    CMP TARGET_BANK_H
    BEQ @go_end
    JMP @sm_sw2
@sm_sw:
    PHA
    PLA
    LDA $00
@sm_sw2:
    LDA CURRENT_BANK_L
    STA $8001
    LDX #$04
@sm_dly:
    DEX
    BNE @sm_dly
    NOP
@bnk_done:
    LDA #$80
    STA $52
    LDA #$05
    STA $5B
    LDA #$00
    STA $5A
    JMP $0062
@go_end:
    JMP do_end_track
@not_bank:
    CMP HUB_LIMIT
    BCS @tmr_idle1
    LDA CURRENT_BANK_L
    CMP NEXT_SEC_BNK_L
    BEQ @chk_pg
    CMP NEXT_SEC_BNK_P1
    BEQ @fire_a
    LDX #$09
@il1:
    DEX
    BNE @il1
    LDA $00
    JMP $0062
@tmr_idle1:
    LDX #$0B
@il2:
    DEX
    BNE @il2
    NOP
    LDA $00
    JMP $0062
@chk_pg:
    LDA $52
    CMP NEXT_SEC_TRIG
    BCS @fire_b
    LDX #$08
@il3:
    DEX
    BNE @il3
    NOP
    NOP
    JMP $0062
@fire_a:
    NOP
    NOP
@fire_b:
    LDA #$06
    STA $5B
    LDA #$20
    STA $5A
    LDX #$06
@il4:
    DEX
    BNE @il4
    LDA $00
    JMP $0062
.pad $0800
.base p7_shared_rom + $100
"""
            p6_code = f"""
p6_shared_rom:
.base $0620
tmr_fast1:
    INC $52
    CLC
    LDA SEC_FRAC_ACC
    ADC #${pages_per_sec_frac:02X}
    STA SEC_FRAC_ACC
    LDA NEXT_SEC_PAGE
    ADC #${pages_mod32_per_sec:02X}
    CMP #$20
    BCC @nw
    SBC #$20
    INC NEXT_SEC_BNK_L
    JMP @aw
@nw:
    PHA
    PLA
    NOP
@aw:
    STA NEXT_SEC_PAGE
    ORA #$80
    STA NEXT_SEC_TRIG
    CLC
    LDA NEXT_SEC_BNK_L
    ADC #${banks_per_sec:02X}
    CMP #63
    BCC @bw
    SBC #63
    JMP @ab
@bw:
    BIT $00
    NOP
@ab:
    STA NEXT_SEC_BNK_L
    CLC
    ADC #$01
    CMP #63
    BCC @p1w
    LDA #$00
    BEQ @ap1
@p1w:
    NOP
    NOP
@ap1:
    STA NEXT_SEC_BNK_P1
    LDA #<tmr_fast2
    STA $5A
    JMP $0062
tmr_fast2:
    INC $52
    INC DIG_S2
    LDA DIG_S2
    CMP #10
    BNE @d_s2
    LDA #$00
    STA DIG_S2
    INC DIG_S1
    LDA DIG_S1
    CMP #6
    BNE @d_s1
    LDA #$00
    STA DIG_S1
    INC DIG_M2
    LDA DIG_M2
    CMP #10
    BNE @d_m2
    LDA #$00
    STA DIG_M2
    INC DIG_M1
    JMP @d_done
@d_s2:
    LDX #$08
@l2:
    DEX
    BNE @l2
    NOP
    JMP @d_done
@d_s1:
    LDX #$05
@l1:
    DEX
    BNE @l1
    JMP @d_done
@d_m2:
    PHA
    PLA
    NOP
    JMP @d_done
@d_done:
    LDA #<tmr_fast3
    STA $5A
    PHA
    PLA
    NOP
    LDA $00
    JMP $0062
tmr_fast3:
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
.base p6_shared_rom + $E0
"""
            p5_tmr_tail = ""
        else:
            p7_code = """
p7_shared_rom:
.base $0700
task_hub:
    INC $52
    LDA $52
    CMP HUB_LIMIT
    BCS @go_wait
    LDA #<tmr_pend_chk
    .byte $8D, $5A, $00
    JMP $005F
@go_wait:
    LDA #<wait_b9
    STA $5A
    JMP $005F
wait_b9:
    INC $52
    LDA $52
    CMP WAIT_TARGET
    BCS @go_chk
    LDA $00
    LDA $00
    JMP $005F
@go_chk:
    LDA #<to_p3_chk
    STA $5A
    JMP $005F
to_p3_chk:
    INC $52
    LDA STOP_FLAG
    BNE @stop_now
    LDA #$03
    STA $5B
    LDA #<pc_prep1a
    STA $5A
    JMP $005F
@stop_now:
    JMP do_end_track
tmr_pend_chk:
    INC $52
    LDA TMR_PENDING
    BNE @go_e2
    LDA #<tmr_chk1
    STA $5A
    NOP
    NOP
    JMP $005F
@go_e2:
    LDA #$E2
    STA $5B
    .byte $8C, $5A, $00
    JMP $005F
tmr_chk1:
    INC $52
    LDA CURRENT_BANK_L
    CMP NEXT_SEC_BNK_L
    BEQ @bnk_eq
    LDA #<tmr_chk1b
    .byte $8D, $5A, $00
    JMP $005F
@bnk_eq:
    LDA #<tmr_chk2
    STA $5A
    JMP $005F
tmr_chk1b:
    INC $52
    LDA NEXT_SEC_BNK_L
    CMP NEXT_SEC_BNK_P1
    BCS @wrapped
    LDA #<tmr_chk_nw1
    .byte $8D, $5A, $00
    JMP $005F
@wrapped:
    LDA #<tmr_chk_wr1
    STA $5A
    JMP $005F
tmr_chk_nw1:
    INC $52
    LDA CURRENT_BANK_L
    CMP NEXT_SEC_BNK_L
    BCS @ok1
    LDA #$00
    .byte $8D, $5A, $00
    JMP $005F
@ok1:
    LDA #<tmr_chk_lt_p5
    STA $5A
    JMP $005F
tmr_chk_wr1:
    INC $52
    LDA CURRENT_BANK_L
    CMP NEXT_SEC_BNK_L
    BCS @fire_wr
    LDA #<tmr_chk_lt_p5
    .byte $8D, $5A, $00
    JMP $005F
@fire_wr:
    LDA #<tmr_to_p6
    STA $5A
    JMP $005F
tmr_chk_lt_p5:
    INC $52
    LDA CURRENT_BANK_L
    CMP NEXT_SEC_BNK_P1
    BCC @fire_p5
    LDA #$00
    .byte $8D, $5A, $00
    JMP $005F
@fire_p5:
    LDA #<tmr_to_p6
    STA $5A
    JMP $005F
tmr_chk2:
    INC $52
    LDA $52
    CMP NEXT_SEC_TRIG
    BCS @sec_fire
    LDA #$00
    .byte $8D, $5A, $00
    JMP $005F
@sec_fire:
    LDA #<tmr_to_p6
    STA $5A
    JMP $005F
tmr_to_p6:
    INC $52
    LDA #$06
    STA $5B
    LDA #$20
    STA $5A
    NOP
    NOP
    JMP $005F
.pad $0800
.base p7_shared_rom + $100
"""
            p6_code = """
p6_shared_rom:
.base $0620
tmr_s2_chk:
    INC $52
    LDA $39
    CMP #$14
    BEQ @s2_ov
    LDA #<tmr_s2_inc
    BNE @s2_go
@s2_ov:
    LDA #<tmr_s2_rst
    NOP
@s2_go:
    STA $5A
    JMP $005F
tmr_s2_rst:
    INC $52
    LDA #$02
    STA $39
    LDA #$03
    STA $3A
    LDA #<tmr_s1_chk
    STA $5A
    JMP $005F
tmr_s2_inc:
    INC $52
    INC $39
    INC $39
    LDA #<tmr_s2_i2
    STA $5A
    JMP $005F
tmr_s2_i2:
    INC $52
    INC $3A
    INC $3A
    LDA #<tmr_to_arm
    STA $5A
    JMP $005F
tmr_s1_chk:
    INC $52
    LDA $37
    CMP #$0C
    BEQ @s1_ov
    LDA #<tmr_s1_inc
    BNE @s1_go
@s1_ov:
    LDA #<tmr_s1_rst
    NOP
@s1_go:
    STA $5A
    JMP $005F
tmr_s1_rst:
    INC $52
    LDA #$02
    STA $37
    LDA #$03
    STA $38
    LDA #<tmr_m2_chk
    STA $5A
    JMP $005F
tmr_s1_inc:
    INC $52
    INC $37
    INC $37
    LDA #<tmr_s1_i2
    STA $5A
    JMP $005F
tmr_s1_i2:
    INC $52
    INC $38
    INC $38
    LDA #<tmr_to_arm
    STA $5A
    JMP $005F
tmr_m2_chk:
    INC $52
    LDA $35
    CMP #$14
    BEQ @m2_ov
    LDA #<tmr_m2_inc
    BNE @m2_go
@m2_ov:
    LDA #<tmr_m2_rst
    NOP
@m2_go:
    STA $5A
    JMP $005F
tmr_m2_rst:
    INC $52
    LDA #$02
    STA $35
    LDA #$03
    STA $36
    LDA #<tmr_to_m1
    STA $5A
    JMP $005F
tmr_m2_inc:
    INC $52
    INC $35
    INC $35
    LDA #<tmr_m2_i2
    STA $5A
    JMP $005F
tmr_m2_i2:
    INC $52
    INC $36
    INC $36
    LDA #<tmr_to_arm
    STA $5A
    JMP $005F
tmr_to_m1:
    INC $52
    LDA #$05
    STA $5B
    LDA #<tmr_m1_inc
    STA $5A
    NOP
    NOP
    JMP $005F
tmr_to_arm:
    INC $52
    LDA #$05
    STA $5B
    LDA #<tmr_arm
    STA $5A
    NOP
    NOP
    JMP $005F
.pad $0700
.base p6_shared_rom + $E0
"""
            p5_tmr_tail = """tmr_m1_inc:
    INC $52
    INC $33
    INC $33
    LDA #<tmr_m1_i2
    STA $5A
    JMP $005F
tmr_m1_i2:
    INC $52
    INC $34
    INC $34
    LDA #<tmr_arm
    STA $5A
    JMP $005F
tmr_arm:
    INC $52
    LDA POLL_BNE_VAL
    STA $58
    LDA #<tmr_d_ret
    STA $5A
    LDA $00
    JMP $005F
tmr_d_ret:
    INC $52
    INC TMR_PENDING
    LDA #$07
    STA $5B
    LDA #<wait_b9
    STA $5A
    JMP $005F
"""

        p5_bank_code = f"""
p5_bank_chk_rom:
.base $0500
bank_chk_l:
    INC $52
    LDA CURRENT_BANK_L
    CMP LAST_BANK_L
    BEQ @chk_h
    LDA #<bank_ret
    BNE @bcl_go
@chk_h:
    LDA #<bank_chk_h
    NOP
@bcl_go:
    STA $5A
    JMP $005F
bank_chk_h:
    INC $52
    LDA CURRENT_BANK_H
    CMP LAST_BANK_H
    BEQ @arm_stop
    LDA #<bank_ret
    BNE @bch_go
@arm_stop:
    LDA #<bank_s1
    NOP
@bch_go:
    STA $5A
    JMP $005F
bank_s1:
    INC $52
    LDA TARGET_END_PAGE
    STA WAIT_TARGET
    LDA #<bank_s2
    STA $5A
    LDA $00
    JMP $005F
bank_s2:
    INC $52
    LDA TARGET_END_HUB
    STA HUB_LIMIT
    LDA #<bank_s3
    STA $5A
    NOP
    NOP
    JMP $005F
bank_s3:
    INC $52
    LDA TARGET_END_FLG
    STA STOP_FLAG
    LDA #<bank_ret
    STA $5A
    NOP
    NOP
    JMP $005F
bank_ret:
    INC $52
    LDA #$07
    STA $5B
    LDA #$00
    STA $5A
    NOP
    NOP
    JMP $005F
{p5_tmr_tail}.pad $05F0
.base p5_bank_chk_rom + $F0
"""

        res_asm = f"""; M268 自动生成资源初始化 Bank (Outer 0, Inner 1)
CURRENT_BANK_L  = $02
CURRENT_BANK_H  = $03
TARGET_BANK_L   = $04
TARGET_BANK_H   = $05
PLAY_MODE       = $09
PPU_CTRL_VAL    = $0D
EXIT_REASON     = $0E
TMR_PENDING     = $11
TEMP_PAD        = $14
LAST_BANK_H     = $15
TARGET_END_PAGE = $16
HUB_LIMIT       = $18
WAIT_TARGET     = $19
STOP_FLAG       = $1A
LAST_BANK_L     = $1B
NEXT_BANK_FN    = $1D
CUR_PAGE        = $20
CUR_OFF         = $21
LAST_DAC        = $22
DIG_M1          = $3B
DIG_M2          = $3C
DIG_S1          = $3D
DIG_S2          = $3E
NEXT_SEC_BNK_L  = $41
NEXT_SEC_PAGE   = $42
NEXT_SEC_TRIG   = $43
SEC_FRAC_ACC    = $44
NORM_BNE_VAL    = $45
POLL_BNE_VAL    = $46
PAD_RELEASED    = $47
VBL_STAGE       = $48
NEXT_SEC_BNK_P1 = $49
MODE_DIRTY      = $4A
SHUFFLE_DIRTY   = $4B
TEMP_A          = $4C
TEMP_B          = $4D
TEMP_C          = $4E
TEMP_D          = $4F

TARGET_END_HUB  = $05F5
TARGET_END_FLG  = $05F6

; 固定链接入口 (位于 $E000 常驻 System Bank 头部)
audio_exit_handler = $E000
pad_exit_now_entry = $E003
Table6000_ROM      = $E006
Table6001_ROM      = $E046

.base $8000
boot_nametable_data:
{build_boot_nametable_asm()}
.pad $8400
main_nametable_data:
{MAIN_NAMETABLE_ASM}
.pad $8800
{build_region_pack("ntsc", c_ntsc, dda_ntsc)}
{build_region_pack("pal", c_pal, dda_pal)}
{build_region_pack("dendy", c_dendy, dda_dendy)}
{p3_code}
{p7_code}
{p6_code}
{p5_bank_code}
.pad $A000
"""
        return res_asm

    def do_compilation(self):
        def log(msg, tag="info"):
            self.root.after(0, lambda m=msg, t=tag: self.log_message(m, t))

        try:
            sample_rate = int(self.bitrate_var.get())
            rom_type = self.rom_type_var.get()
            channel_mode = self.channel_mode_var.get()
            align_flag = self.align_rom_var.get()
            auto_clean = self.auto_clean_var.get()

            max_blocks = self.m268_block_map[rom_type]
            max_audio_banks = max_blocks * 63

            log(f"\n[*] 开始制作 M268 全功能无爆音专辑 | 采样率: {sample_rate} Hz | 曲目: {len(self.tracks)}")

            log("[*] 正在渲染双独立字库 (Outer 0 Inner 0)...")
            font_path = os.path.join(self.src_dir, "font.otf")
            sys_font = ImageFont.truetype(font_path, 16)

            boot_chr_data = bytearray()
            for c in STATIC_ASCII_BOOT: boot_chr_data.extend(render_char_to_tiles(c, sys_font, is_ascii=True))
            for c in STATIC_CHINESE_BOOT: boot_chr_data.extend(render_char_to_tiles(c, sys_font, is_ascii=False))
            boot_chr_data.extend(b'\x00' * (4096 - len(boot_chr_data)))

            main_chr_data = bytearray()
            for c in STATIC_ASCII_MAIN: main_chr_data.extend(render_char_to_tiles(c, sys_font, is_ascii=True))
            for c in STATIC_CHINESE_MAIN: main_chr_data.extend(render_char_to_tiles(c, sys_font, is_ascii=False))
            main_chr_data.extend(b'\x00' * (4096 - len(main_chr_data)))

            font_bank = boot_chr_data + main_chr_data

            log("[*] 正在汇编 M268 引擎资源 Bank (Outer 0 Inner 1)...")
            res_asm_path = os.path.join(self.src_dir, "temp_m268_res.asm")
            res_bin_path = os.path.join(self.src_dir, "res_bank.bin")
            with open(res_asm_path, "w", encoding="utf-8") as f:
                f.write(self.build_resource_bank_asm(sample_rate))

            r_res = subprocess.run([self.asm6f_path, "temp_m268_res.asm", "res_bank.bin"], cwd=self.src_dir, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
            if not os.path.exists(res_bin_path):
                raise Exception(f"资源 Bank 汇编报错:\n{r_res.stderr}\n{r_res.stdout}")
            with open(res_bin_path, "rb") as f:
                res_bank_data = f.read().ljust(8192, b'\x00')[:8192]

            all_audio_banks = [font_bank, res_bank_data]
            toc_starts = []
            toc_ends = []
            toc_end_pages = []
            track_mins, track_secs = [], []
            track_tot_l, track_tot_h = [], []
            actual_included_tracks = []

            current_outer = 0
            current_inner = 2
            total_banks_used = 2

            for i, t in enumerate(self.tracks):
                if total_banks_used >= max_audio_banks:
                    log(f"⚠️ 物理容量已满，忽略第 {i+1} 首及之后曲目！", "error")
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

                subprocess.run(ffmpeg_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW, check=True)

                with open(temp_raw, "rb") as f: data = f.read()
                pcm_7bit = bytearray([b >> 1 for b in data])
                pcm_7bit = dyn_chr_data + pcm_7bit

                max_track_bytes = (max_audio_banks - total_banks_used) * 8192
                if len(pcm_7bit) > max_track_bytes:
                    log(f"⚠️ 曲目 {i+1} 触及容量上限，执行尾部截断！", "error")
                    pcm_7bit = pcm_7bit[:max_track_bytes]

                real_total_bytes = len(pcm_7bit)
                real_audio_bytes = max(0, real_total_bytes - 1280)
                real_duration = max(1, real_audio_bytes // sample_rate)
                if real_duration > 5999:
                    real_duration = 5999

                real_total_pages = max(6, math.ceil(real_total_bytes / 256))
                rem_pages = real_total_pages % 32
                if sample_rate <= 14500:
                    if rem_pages == 0 or rem_pages >= 28:
                        end_page_byte = 0xA0
                    else:
                        end_page_byte = max(0x84, 0x80 + rem_pages)
                else:
                    if rem_pages == 0 or rem_pages >= 22:
                        end_page_byte = 0xA0
                    else:
                        end_page_byte = max(0x81, 0x80 + rem_pages - 1)
                toc_end_pages.append(f"${end_page_byte:02X}")

                rem = len(pcm_7bit) % 8192
                if rem != 0:
                    pcm_7bit.extend(b'\x40' * (8192 - rem))

                banks_needed = len(pcm_7bit) // 8192
                start_outer = current_outer
                start_inner = current_inner

                for chunk_idx in range(banks_needed):
                    all_audio_banks.append(pcm_7bit[chunk_idx * 8192 : (chunk_idx + 1) * 8192])
                    current_inner += 1
                    total_banks_used += 1
                    if current_inner == 63:
                        current_inner = 0
                        current_outer += 1

                end_outer = current_outer
                end_inner = current_inner

                track_mins.append(f"${int(real_duration // 60):02X}")
                track_secs.append(f"${int(real_duration % 60):02X}")
                track_tot_l.append(f"${real_duration & 0xFF:02X}")
                track_tot_h.append(f"${(real_duration >> 8) & 0xFF:02X}")

                toc_starts.append((start_outer, start_inner))
                toc_ends.append((end_outer, end_inner))
                actual_included_tracks.append(t)

                if auto_clean: os.remove(temp_raw)

            track_count = len(actual_included_tracks)
            actual_blocks_needed = max(1, math.ceil(len(all_audio_banks) / 63))
            final_blocks = max_blocks if align_flag else actual_blocks_needed

            log("[*] 正在汇编 M268 常驻主控 System Bank ($E000-$FFFF)...")
            asm_file = os.path.join(self.src_dir, "m268_7bpcm_multi.asm")
            with open(asm_file, "r", encoding="utf-8") as f: asm_code = f.read()

            pages_per_sec_int = sample_rate // 256
            pages_per_sec_frac = sample_rate % 256
            banks_per_sec = pages_per_sec_int // 32
            pages_mod32_per_sec = pages_per_sec_int % 32
            low_rate_fast_tmr = (sample_rate <= 14500)

            asm_code = asm_code.replace("{DEFAULT_HUB_LIMIT}", "$9C" if low_rate_fast_tmr else "$85")
            asm_code = asm_code.replace("{FULL_BANK_WAIT_TARGET}", "$A0" if low_rate_fast_tmr else "$96")
            asm_code = asm_code.replace("{END_HUB_MARGIN}", "$04" if low_rate_fast_tmr else "$11")
            asm_code = asm_code.replace("{PAGES_PER_SEC_INT}", f"${pages_per_sec_int:02X}")
            asm_code = asm_code.replace("{PAGES_PER_SEC_FRAC}", f"${pages_per_sec_frac:02X}")
            asm_code = asm_code.replace("{BANKS_PER_SEC}", f"${banks_per_sec:02X}")
            asm_code = asm_code.replace("{PAGES_MOD32_PER_SEC}", f"${pages_mod32_per_sec:02X}")
            next_step = 1 if low_rate_fast_tmr else 5
            next_mod63 = ",".join(f"${(b + next_step) % 63:02X}" for b in range(63))
            add_banks_mod63 = ",".join(f"${(b + banks_per_sec) % 63:02X}" for b in range(64))
            add_banks_p1_mod63 = ",".join(f"${(b + banks_per_sec + 1) % 63:02X}" for b in range(64))
            asm_code = asm_code.replace("{NEXT_MOD63_TABLE}", next_mod63)
            asm_code = asm_code.replace("{ADD_BANKS_MOD63_TABLE}", add_banks_mod63)
            asm_code = asm_code.replace("{ADD_BANKS_P1_MOD63_TABLE}", add_banks_p1_mod63)

            asm_code = asm_code.replace("{TOC_START_OUTER}", ",".join(f"${o:02X}" for o, _ in toc_starts))
            asm_code = asm_code.replace("{TOC_START_INNER}", ",".join(f"${i:02X}" for _, i in toc_starts))
            asm_code = asm_code.replace("{TOC_END_OUTER}", ",".join(f"${o:02X}" for o, _ in toc_ends))
            asm_code = asm_code.replace("{TOC_END_INNER}", ",".join(f"${i:02X}" for _, i in toc_ends))
            asm_code = asm_code.replace("{TOC_END_PAGE}", ",".join(toc_end_pages))
            asm_code = asm_code.replace("{TRACK_COUNT}", f"${track_count:02X}")
            asm_code = asm_code.replace("{TRACK_COUNT_MINUS_1}", f"${max(0, track_count - 1):02X}")
            asm_code = asm_code.replace("{TRACK_PTRS_L}", "track_time_m:\n    .byte " + ",".join(track_mins))
            asm_code = asm_code.replace("{TRACK_PTRS_H}", "track_time_s:\n    .byte " + ",".join(track_secs))
            asm_code = asm_code.replace("{TRACK_TOT_SEC_L}", "track_tot_sec_l:\n    .byte " + ",".join(track_tot_l))
            asm_code = asm_code.replace("{TRACK_TOT_SEC_H}", "track_tot_sec_h:\n    .byte " + ",".join(track_tot_h))

            temp_asm = os.path.join(self.src_dir, "temp_m268_multi.asm")
            with open(temp_asm, "w", encoding="utf-8") as f: f.write(asm_code)

            sys_bin_path = os.path.join(self.src_dir, "system_bank.bin")
            res_asm = subprocess.run([self.asm6f_path, "temp_m268_multi.asm", "system_bank.bin"], cwd=self.src_dir, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
            if not os.path.exists(sys_bin_path):
                raise Exception(f"System Bank 汇编报错:\n{res_asm.stderr}\n{res_asm.stdout}")

            with open(sys_bin_path, "rb") as f:
                sys_bin_data = f.read()[-8192:].ljust(8192, b'\x00')

            log(f"[*] 正在执行 63+1 规则组装最终 ROM ({final_blocks} Blocks)...")
            prg_16k_chunks = final_blocks * 32
            prg_lsb = prg_16k_chunks & 0xFF
            prg_msb = (prg_16k_chunks >> 8) & 0x0F
            header = bytearray([0x4E, 0x45, 0x53, 0x1A, prg_lsb, 0x00, 0xC0, 0x08, 0x01, prg_msb, 0x00, 0x07, 0x00, 0x00, 0x00, 0x00])

            final_rom = bytearray(header)
            audio_idx = 0
            for _ in range(final_blocks):
                for _ in range(63):
                    if audio_idx < len(all_audio_banks):
                        final_rom.extend(all_audio_banks[audio_idx])
                        audio_idx += 1
                    else:
                        final_rom.extend(b'\x40' * 8192)
                final_rom.extend(sys_bin_data)

            align_label = "卡带" if align_flag else "模拟器"
            final_out = os.path.join(self.base_dir, f"ALBUM_M268_{track_count}T_{sample_rate}Hz_{align_label}.nes")
            with open(final_out, "wb") as f: f.write(final_rom)

            log(f"✅ 生成完毕！实际打包 {track_count} 首 ({final_blocks} Blocks)，已保存为: {os.path.basename(final_out)}", "success")
            self.root.after(0, lambda: messagebox.showinfo("成功", f"M268 专辑打包完毕！\n保存为：{os.path.basename(final_out)}"))

        except Exception as e:
            err_msg = str(e)
            log(f"❌ 编译失败: {err_msg}", "error")
            self.root.after(0, lambda msg=err_msg: messagebox.showerror("错误", msg))
        finally:
            if hasattr(self, 'auto_clean_var') and self.auto_clean_var.get():
                for f_name in ["temp_m268_res.asm", "res_bank.bin", "temp_m268_multi.asm", "system_bank.bin"]:
                    p = os.path.join(self.src_dir, f_name)
                    if os.path.exists(p): os.remove(p)
            self.root.after(0, lambda: self.set_ui_state("normal"))


if __name__ == "__main__":
    root = tk.Tk()
    app = M268AlbumCompilerGUI(root)
    root.mainloop()