#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# 编译命令: pyinstaller --noconsole --onefile --name "FC音乐ROM极速编译工具" "FC音乐ROM极速编译工具.py"

import os
import sys
import subprocess
import re
import shutil
import threading
import math
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext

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

PCM_FREQS = [str(round(1789773 / math.floor(1789773 / int((k * 1000) / 8)))) for k in range(32, 353, 8)]

PCM_RESAMPLE_FILTER = "volume=0.98,aresample=filter_size=64:phase_shift=10:dither_method=triangular"


# ==============================================================================
# 统一零页热核 ($0050-$00BF) + 跨页流水线 ($0300-$03FF) 0抖动 PCM 引擎生成器
# 支持: mmc3 / m159 / m342 / m268 / mmc5_prg / mmc5_chr / m551_prg / m551_chr
# 特性: 零页热核绝无跨页惩罚 + 直落式公共延时(37c基准) + 自动1c偏移消除 + 寄存器安全占位
# ==============================================================================
def _pad_safe(n):
    """生成严格 n 周期占位代码 (n != 1)，绝不修改 A/X/Y/C/栈。"""
    if n <= 0:
        return ""
    table = {
        2: "    NOP\n",
        3: "    BIT $00\n",
        4: "    NOP\n    NOP\n",
        5: "    NOP\n    BIT $00\n",
        6: "    BIT $00\n    BIT $00\n",
        7: "    NOP\n    NOP\n    BIT $00\n",
        8: "    NOP\n    BIT $00\n    BIT $00\n",
        9: "    BIT $00\n    BIT $00\n    BIT $00\n",
        10: "    NOP\n    NOP\n    BIT $00\n    BIT $00\n",
        11: "    NOP\n    BIT $00\n    BIT $00\n    BIT $00\n",
        12: "    BIT $00\n    BIT $00\n    BIT $00\n    BIT $00\n",
        13: "    NOP\n    NOP\n    BIT $00\n    BIT $00\n    BIT $00\n",
    }
    if n in table:
        return table[n]
    out = ""
    rem = n
    while rem >= 7 and rem != 8:
        if rem - 7 == 1:
            break
        out += "    PHA\n    PLA\n"
        rem -= 7
    out += table.get(rem, "")
    return out


def _zp_delay_preserve_x(rem, label):
    """在零页内生成严格 rem 周期延时，保护 X (暂存 $1F)，绝不跨页。"""
    if rem <= 0:
        return ""
    if rem <= 28:
        out = ""
        rc = rem
        while rc >= 7 and rc != 8:
            if rc - 7 == 1:
                break
            out += "    PHA\n    PLA\n"
            rc -= 7
        return out + _pad_safe(rc)
    # STX $1F (3) + LDX #n (2) + (5n - 1) + LDX $1F (3) + tail(m) = 5n + 7 + m
    n = (rem - 7) // 5
    m = rem - (5 * n + 7)
    if m == 1:
        n -= 1
        m = 6
    code = (
        "    STX $1F\n"
        f"    LDX #${n:02X}\n"
        f"{label}:\n"
        "    DEX\n"
        f"    BNE {label}\n"
        "    LDX $1F\n"
    )
    return code + _pad_safe(m)


def _get_region_cycles(sample_rate, region_id):
    ntsc_cycles = max(37, int(round(1789773.0 / sample_rate)))
    if region_id == "ntsc":
        return ntsc_cycles, 0
    true_hz = 1789773.0 / ntsc_cycles
    cpu_freq = 1662607.0 if region_id == "pal" else 1773448.0
    fc = cpu_freq / true_hz
    c_base = int(math.floor(fc))
    dda_step = int(round((fc - c_base) * 256.0 * (256.0 / 255.0)))
    if dda_step >= 256:
        c_base += 1
        dda_step = 0
    return c_base, dda_step


def build_single_pcm_engines(mapper_kind, sample_rate, dac_addr="$4011", prefix="eng"):
    """为 NTSC / PAL / Dendy 生成完整零页热核($0050, $70B) + 跨页流水线($0300, $100B)。"""
    is_chr = mapper_kind in ("mmc5_chr", "m551_chr")
    read_inst = "    LDA $2007\n" if is_chr else "    LDA $8000, Y\n"

    all_blocks = []
    for region_id in ("ntsc", "pal", "dendy"):
        R = f"{prefix}_{region_id}"
        c_base, dda_step = _get_region_cycles(sample_rate, region_id)
        is_ntsc = (region_id == "ntsc")

        # 37c 基准: 15c(热核进入$03xx) + 19c(处理体) + 3c(JMP common_dly) = 37c
        # 若 c_base == 38，自动启用 shift_1c (+1c 处理体) 避开 1 周期黑洞
        shift_1c = (c_base == 38)
        s1 = 1 if shift_1c else 0
        rem_pc = max(0, c_base - (38 if shift_1c else 37))

        # M268 大 Bank 切换(写 $8001/$6000/$6001) 基准 40c (若 c_base==41 则 +1c 避开 1c 黑洞)
        m268_big_s1 = (mapper_kind == "m268" and c_base == 41)
        if mapper_kind == "m268":
            if c_base >= 42:
                # common_dly (37c) -> BIT $00 (3c) -> common_dly_big (40c) -> delay(c_base-40) -> ram_loop
                common_dly_asm = (
                    f"common_dly_{R}:\n"
                    "    BIT $00\n"
                    f"common_dly_big_{R}:\n"
                    + _zp_delay_preserve_x(c_base - 40, f"dlyb_{R}")
                )
            elif c_base == 41:
                # common_dly (37c) -> NOP;NOP (4c) -> common_dly_big (41c, 空) -> ram_loop
                common_dly_asm = (
                    f"common_dly_{R}:\n"
                    "    NOP\n    NOP\n"
                    f"common_dly_big_{R}:\n"
                )
            elif c_base == 40:
                common_dly_asm = (
                    f"common_dly_{R}:\n"
                    "    BIT $00\n"
                    f"common_dly_big_{R}:\n"
                )
            else:
                # c_base = 37, 38, 39
                common_dly_asm = (
                    f"common_dly_{R}:\n"
                    + _zp_delay_preserve_x(rem_pc, f"dlyp_{R}")
                    + f"common_dly_big_{R}:\n"
                )
        else:
            common_dly_asm = (
                f"common_dly_{R}:\n"
                + _zp_delay_preserve_x(rem_pc, f"dlyp_{R}")
            )

        if is_ntsc:
            rem_main = max(0, c_base - 16)
            normal_body = (
                _zp_delay_preserve_x(rem_main, f"dlym_{R}")
                + f"    JMP ram_loop_{R}\n"
            )
        else:
            rem_main = max(0, c_base - 29)
            normal_body = (
                "    LDA $10\n"
                "    CLC\n"
                f"    ADC #${dda_step:02X}\n"
                "    STA $10\n"
                f"    BCC no_ext_{R}\n"
                "    NOP\n"
                f"no_ext_{R}:\n"
                + _zp_delay_preserve_x(rem_main, f"dlym_{R}")
                + f"    JMP ram_loop_{R}\n"
            )

        zp_code = f"""
{R}_zp_rom:
.base $0050
{common_dly_asm}ram_loop_{R}:
{read_inst}    STA {dac_addr}
    INY
    BNE normal_path_{R}
pc_jmp_{R}:
    JMP $0300
normal_path_{R}:
{normal_body}.pad $00C0
.base {R}_zp_rom + $70
"""

        # 符号引用辅助 (用于零页/绝对寻址精确控周期)
        pg_sym = f"ram_loop_{R}+2"
        pc_sym = f"pc_jmp_{R}+1"
        cdly = f"common_dly_{R}"
        cdly_big = f"common_dly_big_{R}"

        lda_pg_34 = (f"    .byte $AD\n    .word {pg_sym}" if shift_1c else f"    LDA {pg_sym}")
        lda_14_34 = ("    .byte $AD, $14, $00" if shift_1c else "    LDA $14")
        sta_pc_4 = f"    .byte $8D\n    .word {pc_sym}"
        sty_pc_34 = (f"    .byte $8C\n    .word {pc_sym}" if shift_1c else f"    STY {pc_sym}")

        if mapper_kind in ("mmc3", "m159"):
            bank_reg = "$8001" if mapper_kind == "mmc3" else "$8008"
            last_pg = "$9F" if mapper_kind == "mmc3" else "$BF"
            sta_pg_4 = f"    .byte $8D\n    .word {pg_sym}"
            p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #{last_pg}
    BEQ @arm
{_pad_safe(7)}    JMP {cdly}
@arm:
    LDA #<p3_bank_{R}
{sta_pc_4}
    JMP {cdly}
p3_bank_{R}:
    INX
    CPX #END_BANK
    BEQ @end
    STX {bank_reg}
    LDA #$80
{sta_pg_4}
{sty_pc_34}
    JMP {cdly}
@end:
    JMP PlayOver
"""
        elif mapper_kind == "mmc5_prg":
            sta_pg_4 = f"    .byte $8D\n    .word {pg_sym}"
            p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$9F
    BEQ @arm
{_pad_safe(7)}    JMP {cdly}
@arm:
    LDA #<p3_bank_{R}
{sta_pc_4}
    JMP {cdly}
p3_bank_{R}:
    INX
    .if END_IS_CHR == 0
    CPX #($80 + END_BANK_L + 1)
    .else
    CPX #$FF
    .endif
    BEQ @end
    STX $5114
    LDA #$80
{sta_pg_4}
{sty_pc_34}
    JMP {cdly}
@end:
    .if END_IS_CHR == 0
    JMP PlayOver
    .else
    JMP ChrInit
    .endif
"""
        elif mapper_kind == "mmc5_chr":
            stx_11_34 = ("    .byte $8E, $11, $00" if shift_1c else "    STX $11")
            p3_body = f"""p3_normal_{R}:
    INC $14
{lda_14_34}
    CMP #$0B
    BEQ @arm
{_pad_safe(7)}    JMP {cdly}
@arm:
    LDA #<p3_p1_{R}
{sta_pc_4}
    JMP {cdly}
p3_p1_{R}:
    INX
{stx_11_34}
    BEQ @hi
    LDA #<p3_p1_nop_{R}
    STA {pc_sym}
{_pad_safe(7)}    JMP {cdly}
@hi:
    INC $12
    LDA #<p3_p1b_{R}
{sta_pc_4}
    JMP {cdly}
p3_p1_nop_{R}:
    LDA #<p3_p2_{R}
    STA {pc_sym}
{_pad_safe(14 + s1)}    JMP {cdly}
p3_p1b_{R}:
    LDA $12
    STA $5130
    LDA #<p3_p2_{R}
    STA {pc_sym}
{_pad_safe(7 + s1)}    JMP {cdly}
p3_p2_{R}:
    STY $14
    CPX #CHR_STOP_L
    BEQ @chk_h
    LDA #<p3_arm_{R}
    STA {pc_sym}
{_pad_safe(7 + s1)}    JMP {cdly}
@chk_h:
    LDA #<p3_chk_h_{R}
    STA {pc_sym}
{_pad_safe(6 + s1)}    JMP {cdly}
p3_arm_{R}:
    LDA #<do_chr_bank_{R}
    STA {pc_sym}
{_pad_safe(14 + s1)}    JMP {cdly}
p3_chk_h_{R}:
    LDA $12
    CMP #CHR_STOP_H
    BEQ @end
    LDA #<do_chr_bank_{R}
    STA {pc_sym}
{_pad_safe(7 + s1)}    JMP {cdly}
@end:
    LDA #<p3_end_{R}
    STA {pc_sym}
{_pad_safe(6 + s1)}    JMP {cdly}
do_chr_bank_{R}:
    STX $5123
    STY $2006
    STY $2006
    LDA $2007
{sty_pc_34}
    JMP {cdly}
p3_end_{R}:
    JMP PlayOver
"""
        elif mapper_kind == "m551_prg":
            lda_11_34 = ("    .byte $AD, $11, $00" if shift_1c else "    LDA $11")
            sta_pc_34 = (sta_pc_4 if shift_1c else f"    STA {pc_sym}")
            p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$F9
    BEQ @arm
{_pad_safe(7)}    JMP {cdly}
@arm:
    LDA #<p3_p1_{R}
{sta_pc_4}
    JMP {cdly}
p3_p1_{R}:
    INC {pg_sym}
    INC $11
    LDA #<p3_p2_{R}
    STA {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
p3_p2_{R}:
    INC {pg_sym}
    LDA $11
    LSR A
    LSR A
    TAX
    LDA #<p3_p3_{R}
{sta_pc_34}
    JMP {cdly}
p3_p3_{R}:
    INC {pg_sym}
{lda_11_34}
    AND #$03
    STA $14
    LDA #<p3_p3b_{R}
{sta_pc_4}
    JMP {cdly}
p3_p3b_{R}:
    INC {pg_sym}
    ASL $14
    LDA #<p3_p4_{R}
    STA {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
p3_p4_{R}:
    INC {pg_sym}
{lda_11_34}
    CMP #END_BANK
    BEQ @end
    LDA #<do_prg_bank_{R}
    STA {pc_sym}
{_pad_safe(2)}    JMP {cdly}
@end:
    LDA #<p3_end_{R}
{sta_pc_4}
    JMP {cdly}
do_prg_bank_{R}:
    STX $4802
    LDA $14
    STA $4801
    LDA #$80
    STA {pg_sym}
{sty_pc_34}
    JMP {cdly}
p3_end_{R}:
    JMP PrgEndHandler
"""
        elif mapper_kind == "m551_chr":
            p3_body = f"""p3_normal_{R}:
    INC $14
{lda_14_34}
    CMP #$1E
    BEQ @arm
{_pad_safe(7)}    JMP {cdly}
@arm:
    LDA #<p3_prep_{R}
{sta_pc_4}
    JMP {cdly}
p3_prep_{R}:
    STY $14
    INX
    CPX #CHR_END_BANK
    BEQ @end
    LDA #<do_chr_bank_{R}
    STA {pc_sym}
{_pad_safe(5 + s1)}    JMP {cdly}
@end:
    LDA #<p3_end_{R}
    STA {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
do_chr_bank_{R}:
    STX $4803
    STY $2006
    STY $2006
    LDA $2007
{sty_pc_34}
    JMP {cdly}
p3_end_{R}:
    JMP PlayOver
"""
        elif mapper_kind == "m342":
            lda_11_34 = ("    .byte $AD, $11, $00" if shift_1c else "    LDA $11")
            lda_12_34 = ("    .byte $AD, $12, $00" if shift_1c else "    LDA $12")
            sta_pc_34 = (sta_pc_4 if shift_1c else f"    STA {pc_sym}")
            p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$BB
    BEQ @arm
{_pad_safe(7)}    JMP {cdly}
@arm:
    LDA #<p3_p1_{R}
{sta_pc_4}
    JMP {cdly}
p3_p1_{R}:
    INC {pg_sym}
    INC $11
    BEQ @is_big
    LDA #<p3_p2_sm_{R}
    STA {pc_sym}
{_pad_safe(2 + s1)}    JMP {cdly}
@is_big:
    LDA #<p3_p2_bg_{R}
{sta_pc_4}
{_pad_safe(s1 * 0)}    JMP {cdly}
p3_p2_sm_{R}:
    INC {pg_sym}
    LDA #<do_sm_{R}
    STA $13
    LDA #<p3_p3_{R}
    STA {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
p3_p2_bg_{R}:
    INC {pg_sym}
    INC $12
    LDA #<p3_p2b_bg_{R}
    STA {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
p3_p2b_bg_{R}:
    INC {pg_sym}
    LDA #<do_bg_{R}
    STA $13
    LDA #<p3_p3_{R}
    STA {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
p3_p3_{R}:
    INC {pg_sym}
{lda_11_34}
    CMP #PLAY_BANKS_L
    BEQ @l_hit
    LDA #<p3_arm_{R}
{sta_pc_4}
    JMP {cdly}
@l_hit:
    LDA #<p3_chk_h_{R}
{sta_pc_34}
    JMP {cdly}
p3_arm_{R}:
    INC {pg_sym}
    LDA $13
    STA {pc_sym}
{_pad_safe(8 + s1)}    JMP {cdly}
p3_chk_h_{R}:
    INC {pg_sym}
{lda_12_34}
    CMP #PLAY_BANKS_H
    BEQ @is_end
    LDA $13
{sta_pc_34}
    JMP {cdly}
@is_end:
    LDA #<p3_end_{R}
{sta_pc_34}
    JMP {cdly}
do_sm_{R}:
    LDA $11
    STA $5001
    LDA #$80
    STA {pg_sym}
    STY {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
do_bg_{R}:
    STY $5001
    LDA $12
    STA $5000
    LDA #$80
    STA {pg_sym}
{sty_pc_34}
    JMP {cdly}
p3_end_{R}:
    JMP PlayOver
"""
            # 修正 p3_p1 @is_big 在 shift_1c=True 时补足 20c
            if shift_1c:
                p3_body = p3_body.replace(
                    f"@is_big:\n    LDA #<p3_p2_bg_{R}\n{sta_pc_4}\n",
                    f"@is_big:\n    LDA #<p3_p2_bg_{R}\n    STA {pc_sym}\n    NOP\n"
                )
            # p3_p1 路径对齐: 5+5+2+2+3+2 = 19c; 若走 sm (5+5+2+2+3+2=19), @is_big 为 5+5+3+2+4=19c
            # 注意 sm 有 2 步 (p2_sm -> p3_p3 -> p3_arm -> do_sm), bg 有 3 步 (p2_bg -> p2b_bg -> p3_p3 -> p3_arm -> do_bg)
            # 统一让 sm 也走 3 步 (p2_sm -> p2b_sm -> p3_p3) 才能对齐到页面 $BF!
            p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$BA
    BEQ @arm
{_pad_safe(7)}    JMP {cdly}
@arm:
    LDA #<p3_p1_{R}
{sta_pc_4}
    JMP {cdly}
p3_p1_{R}:
    INC {pg_sym}
    INC $11
    BEQ @is_big
    LDA #<p3_p2_sm_{R}
    STA {pc_sym}
{_pad_safe(2 + s1)}    JMP {cdly}
@is_big:
    LDA #<p3_p2_bg_{R}
{"    STA " + pc_sym + "\n    NOP" if shift_1c else sta_pc_4}
    JMP {cdly}
p3_p2_sm_{R}:
    INC {pg_sym}
    LDA #<p3_p2b_sm_{R}
    STA {pc_sym}
{_pad_safe(9 + s1)}    JMP {cdly}
p3_p2b_sm_{R}:
    INC {pg_sym}
    LDA #<do_sm_{R}
    STA $13
    LDA #<p3_p3_{R}
    STA {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
p3_p2_bg_{R}:
    INC {pg_sym}
    INC $12
    LDA #<p3_p2b_bg_{R}
    STA {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
p3_p2b_bg_{R}:
    INC {pg_sym}
    LDA #<do_bg_{R}
    STA $13
    LDA #<p3_p3_{R}
    STA {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
p3_p3_{R}:
    INC {pg_sym}
{lda_11_34}
    CMP #PLAY_BANKS_L
    BEQ @l_hit
    LDA #<p3_arm_{R}
{sta_pc_4}
    JMP {cdly}
@l_hit:
    LDA #<p3_chk_h_{R}
{sta_pc_34}
    JMP {cdly}
p3_arm_{R}:
    INC {pg_sym}
    LDA $13
    STA {pc_sym}
{_pad_safe(8 + s1)}    JMP {cdly}
p3_chk_h_{R}:
    INC {pg_sym}
{lda_12_34}
    CMP #PLAY_BANKS_H
    BEQ @is_end
    LDA $13
{sta_pc_34}
    JMP {cdly}
@is_end:
    LDA #<p3_end_{R}
{sta_pc_34}
    JMP {cdly}
do_sm_{R}:
    LDA $11
    STA $5001
    LDA #$80
    STA {pg_sym}
    STY {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
do_bg_{R}:
    STY $5001
    LDA $12
    STA $5000
    LDA #$80
    STA {pg_sym}
{sty_pc_34}
    JMP {cdly}
p3_end_{R}:
    JMP PlayOver
"""
        elif mapper_kind == "m268":
            lda_11_34 = ("    .byte $AD, $11, $00" if shift_1c else "    LDA $11")
            lda_12_34 = ("    .byte $AD, $12, $00" if shift_1c else "    LDA $12")
            sta_pc_34 = (sta_pc_4 if shift_1c else f"    STA {pc_sym}")
            sty_big_34 = (f"    .byte $8C\n    .word {pc_sym}" if m268_big_s1 else f"    STY {pc_sym}")
            # M268 8KB (32页 $80..$9F): 在 $96 触发 9 页准备链 ($97..$9E), $9F 执行切 Bank
            p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$97
    BEQ @arm
{_pad_safe(7)}    JMP {cdly}
@arm:
    LDA #<p3_p1a_{R}
{sta_pc_4}
    JMP {cdly}
p3_p1a_{R}:
    INC {pg_sym}
    INC $11
    LDA #<p3_p1b_{R}
    STA {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
p3_p1b_{R}:
    INC {pg_sym}
{lda_11_34}
    CMP #63
    BEQ @is_big
    LDA #<p3_sm_w_{R}
    STA {pc_sym}
{_pad_safe(2)}    JMP {cdly}
@is_big:
    LDA #<p3_bg1_{R}
{sta_pc_4}
    JMP {cdly}
p3_sm_w_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$9D
    BEQ @go_p3
    LDA #<do_sm_{R}
    STA $13
{_pad_safe(2)}    JMP {cdly}
@go_p3:
    LDA #<p3_p3_{R}
{sta_pc_4}
    JMP {cdly}
p3_bg1_{R}:
    INC {pg_sym}
    STY $11
    INC $12
    LDA #<p3_bg2_{R}
    STA {pc_sym}
{_pad_safe(1 + s1) if s1 else ""}    JMP {cdly}
p3_bg2_{R}:
    INC {pg_sym}
    LDX $12
    LDA Table6001_ROM, X
    STA bb6001_{R}+1
    LDA #<p3_bg3_{R}
{sta_pc_34}
    JMP {cdly}
p3_bg3_{R}:
    INC {pg_sym}
    LDA Table6000_ROM, X
    TAX
    LDA #<p3_bg4_{R}
    STA {pc_sym}
{_pad_safe(3 + s1)}    JMP {cdly}
p3_bg4_{R}:
    INC {pg_sym}
    LDA #<do_bg_{R}
    STA $13
    LDA #<p3_p3_{R}
    STA {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
p3_p3_{R}:
    INC {pg_sym}
{lda_11_34}
    CMP #END_INNER
    BEQ @l_hit
    LDA #<p3_arm_{R}
{sta_pc_4}
    JMP {cdly}
@l_hit:
    LDA #<p3_chk_h_{R}
{sta_pc_34}
    JMP {cdly}
p3_arm_{R}:
    INC {pg_sym}
    LDA $13
    STA {pc_sym}
{_pad_safe(8 + s1)}    JMP {cdly}
p3_chk_h_{R}:
    INC {pg_sym}
{lda_12_34}
    CMP #END_OUTER
    BEQ @is_end
    LDA $13
{sta_pc_34}
    JMP {cdly}
@is_end:
    LDA #<p3_end_{R}
{sta_pc_34}
    JMP {cdly}
do_sm_{R}:
    LDA $11
    STA $8001
    LDA #$80
    STA {pg_sym}
    STY {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
do_bg_{R}:
    STY $8001
    STX $6000
bb6001_{R}:
    LDA #$00
    STA $6001
    LDA #$80
    STA {pg_sym}
{sty_big_34}
    JMP {cdly_big}
p3_end_{R}:
    JMP PlayOver
"""
            # 修正 p3_bg1: INC(5) + STY $11(3) + INC $12(5) + LDA#(2) + STA(3/4) = 18/19c
            p3_body = p3_body.replace(
                f"p3_bg1_{R}:\n    INC {pg_sym}\n    STY $11\n    INC $12\n    LDA #<p3_bg2_{R}\n    STA {pc_sym}\n{_pad_safe(1 + s1) if s1 else ''}    JMP {cdly}",
                (
                    f"p3_bg1_{R}:\n    INC {pg_sym}\n"
                    + ("    .byte $8C, $11, $00\n" if shift_1c else "    STY $11\n")
                    + f"    INC $12\n    LDA #<p3_bg2_{R}\n{sta_pc_4}\n    JMP {cdly}"
                )
            )
            # 修正 p3_bg2: INC(5) + LDX $12(3) + LDA abs,X(4) + STA abs(4) + LDA#(2) + STA(3) = 21c -> 改为拆开或跳过?
            # 检查: 5+3+4+4+2+3 = 21c! 需要压回 19c: 把 LDX $12 (3c) 放进 p3_bg1!
            # 重算 p3_bg1: INC(5) + STY $11(3) + INC $12(5) + LDX $12(3) -> 16c, 再加 LDA#+STA = 21c;
            # 改用 2 步: p3_bg2(LDA Table6001 -> STA bb6001+1) 不在同步做 LDX $12!
            # 只需把 p3_sm_w 的 CMP #$9D 改为 CMP #$9E 并在 $96 启动即可腾出 1 页!
            p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$97
    BEQ @arm
{_pad_safe(7)}    JMP {cdly}
@arm:
    LDA #<p3_p1a_{R}
{sta_pc_4}
    JMP {cdly}
p3_p1a_{R}:
    INC {pg_sym}
    INC $11
    LDA #<p3_p1b_{R}
    STA {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
p3_p1b_{R}:
    INC {pg_sym}
{lda_11_34}
    CMP #63
    BEQ @is_big
    LDA #<p3_sm_w_{R}
    STA {pc_sym}
{_pad_safe(2)}    JMP {cdly}
@is_big:
    LDA #<p3_bg1_{R}
{sta_pc_4}
    JMP {cdly}
p3_sm_w_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$9D
    BEQ @go_p3
    LDA #<do_sm_{R}
    STA $13
{_pad_safe(2)}    JMP {cdly}
@go_p3:
    LDA #<p3_p3_{R}
{sta_pc_4}
    JMP {cdly}
p3_bg1_{R}:
    INC {pg_sym}
    STY $11
    INC $12
    LDA #<p3_bg1b_{R}
{sta_pc_4 if not shift_1c else f"    STA {pc_sym}\n    NOP"}
    JMP {cdly}
p3_bg1b_{R}:
    INC {pg_sym}
    LDX $12
    LDA #<do_bg_{R}
    STA $13
    LDA #<p3_bg2_{R}
{sta_pc_34}
    JMP {cdly}
p3_bg2_{R}:
    INC {pg_sym}
    LDA Table6001_ROM, X
    STA bb6001_{R}+1
    LDA #<p3_bg3_{R}
    STA {pc_sym}
{_pad_safe(s1) if s1 else ""}    JMP {cdly}
p3_bg3_{R}:
    INC {pg_sym}
    LDA Table6000_ROM, X
    TAX
    LDA #<p3_p3_{R}
    STA {pc_sym}
{_pad_safe(3 + s1)}    JMP {cdly}
p3_p3_{R}:
    INC {pg_sym}
{lda_11_34}
    CMP #END_INNER
    BEQ @l_hit
    LDA #<p3_arm_{R}
{sta_pc_4}
    JMP {cdly}
@l_hit:
    LDA #<p3_chk_h_{R}
{sta_pc_34}
    JMP {cdly}
p3_arm_{R}:
    INC {pg_sym}
    LDA $13
    STA {pc_sym}
{_pad_safe(8 + s1)}    JMP {cdly}
p3_chk_h_{R}:
    INC {pg_sym}
{lda_12_34}
    CMP #END_OUTER
    BEQ @is_end
    LDA $13
{sta_pc_34}
    JMP {cdly}
@is_end:
    LDA #<p3_end_{R}
{sta_pc_34}
    JMP {cdly}
do_sm_{R}:
    LDA $11
    STA $8001
    LDA #$80
    STA {pg_sym}
    STY {pc_sym}
{_pad_safe(4 + s1)}    JMP {cdly}
do_bg_{R}:
    STY $8001
    STX $6000
bb6001_{R}:
    LDA #$00
    STA $6001
    LDA #$80
    STA {pg_sym}
{sty_big_34}
    JMP {cdly_big}
p3_end_{R}:
    JMP PlayOver
"""
            # 精确校准 p3_bg1 (19/20c), p3_bg1b (5+3+2+3+2+3=18c -> abs STA=19c, +LDX abs=20c), p3_bg2 (5+4+4+2+3=18c -> abs STA=19c, +1=20c)
            p3_body = p3_body.replace(
                f"p3_bg1_{R}:\n    INC {pg_sym}\n    STY $11\n    INC $12\n    LDA #<p3_bg1b_{R}\n{sta_pc_4 if not shift_1c else f'    STA {pc_sym}\n    NOP'}\n    JMP {cdly}",
                (
                    f"p3_bg1_{R}:\n    INC {pg_sym}\n"
                    + ("    .byte $8C, $11, $00\n" if shift_1c else "    STY $11\n")
                    + f"    INC $12\n    LDA #<p3_bg1b_{R}\n{sta_pc_4}\n    JMP {cdly}"
                )
            )
            p3_body = p3_body.replace(
                f"p3_bg1b_{R}:\n    INC {pg_sym}\n    LDX $12\n    LDA #<do_bg_{R}\n    STA $13\n    LDA #<p3_bg2_{R}\n{sta_pc_34}\n    JMP {cdly}",
                (
                    f"p3_bg1b_{R}:\n    INC {pg_sym}\n"
                    + ("    .byte $AE, $12, $00\n" if shift_1c else "    LDX $12\n")
                    + f"    LDA #<do_bg_{R}\n    STA $13\n    LDA #<p3_bg2_{R}\n{sta_pc_4}\n    JMP {cdly}"
                )
            )
            p3_body = p3_body.replace(
                f"p3_bg2_{R}:\n    INC {pg_sym}\n    LDA Table6001_ROM, X\n    STA bb6001_{R}+1\n    LDA #<p3_bg3_{R}\n    STA {pc_sym}\n{_pad_safe(s1) if s1 else ''}    JMP {cdly}",
                (
                    f"p3_bg2_{R}:\n    INC {pg_sym}\n    LDA Table6001_ROM, X\n    STA bb6001_{R}+1\n    LDA #<p3_bg3_{R}\n"
                    + (f"    STA {pc_sym}\n    NOP\n" if shift_1c else f"{sta_pc_4}\n")
                    + f"    JMP {cdly}"
                )
            )
        else:
            raise ValueError(f"Unknown mapper_kind: {mapper_kind}")

        p3_code = f"""
{R}_p3_rom:
.base $0300
{p3_body}.pad $0400
.base {R}_p3_rom + $100
"""
        all_blocks.append(zp_code + p3_code)

    return "\n".join(all_blocks)

def build_dual_pcm_engines(mapper_kind, sample_rate, dac_addr="$4011", prefix="dual", has_chr=True):
    """生成 PRG+CHR 0周期无缝交接引擎: 零页双读取头($0050, $70B) + PRG流水线($0300, $100B) + CHR流水线($0400, $100B)。"""
    all_blocks = []
    for region_id in ("ntsc", "pal", "dendy"):
        R = f"{prefix}_{region_id}"
        c_base, dda_step = _get_region_cycles(sample_rate, region_id)
        is_ntsc = (region_id == "ntsc")

        shift_1c = (c_base == 38)
        s1 = 1 if shift_1c else 0
        rem_pc = max(0, c_base - (38 if shift_1c else 37))

        if is_ntsc:
            rem_main = max(0, c_base - 16)
            normal_body = (
                _zp_delay_preserve_x(rem_main, f"dlym_{R}")
                + f"norm_jmp_{R}:\n    JMP ram_loop_prg_{R}\n"
            )
        else:
            rem_main = max(0, c_base - 29)
            normal_body = (
                "    LDA $10\n"
                "    CLC\n"
                f"    ADC #${dda_step:02X}\n"
                "    STA $10\n"
                f"    BCC no_ext_{R}\n"
                "    NOP\n"
                f"no_ext_{R}:\n"
                + _zp_delay_preserve_x(rem_main, f"dlym_{R}")
                + f"norm_jmp_{R}:\n    JMP ram_loop_prg_{R}\n"
            )

        zp_code = f"""
{R}_zp_rom:
.base $0050
common_dly_prg_{R}:
{_zp_delay_preserve_x(rem_pc, f"dlypp_{R}")}ram_loop_prg_{R}:
    LDA $8000, Y
    STA {dac_addr}
    INY
    BNE normal_path_{R}
pc_jmp_prg_{R}:
    JMP $0300
common_dly_chr_{R}:
{_zp_delay_preserve_x(rem_pc, f"dlypc_{R}")}ram_loop_chr_{R}:
    LDA $2007
    STA {dac_addr}
    INY
    BNE normal_path_{R}
pc_jmp_chr_{R}:
    JMP $0400
normal_path_{R}:
{normal_body}.pad $00C0
.base {R}_zp_rom + $70
"""

        pg_sym = f"ram_loop_prg_{R}+2"
        pc_p = f"pc_jmp_prg_{R}+1"
        pc_c = f"pc_jmp_chr_{R}+1"
        nj_sym = f"norm_jmp_{R}+1"
        cdly_p = f"common_dly_prg_{R}"
        cdly_c = f"common_dly_chr_{R}"

        lda_pg_34 = (f"    .byte $AD\n    .word {pg_sym}" if shift_1c else f"    LDA {pg_sym}")
        lda_11_34 = ("    .byte $AD, $11, $00" if shift_1c else "    LDA $11")
        lda_14_34 = ("    .byte $AD, $14, $00" if shift_1c else "    LDA $14")
        sta_pg_34 = (f"    .byte $8D\n    .word {pg_sym}" if shift_1c else f"    STA {pg_sym}")
        sta_pg_4 = f"    .byte $8D\n    .word {pg_sym}"
        sta_pc_34 = (f"    .byte $8D\n    .word {pc_p}" if shift_1c else f"    STA {pc_p}")
        sta_pc_4 = f"    .byte $8D\n    .word {pc_p}"
        sta_pc_45 = (f"    STA {pc_p}\n    NOP" if shift_1c else sta_pc_4)
        sty_pc_34 = (f"    .byte $8C\n    .word {pc_p}" if shift_1c else f"    STY {pc_p}")
        sty_pc_4 = f"    .byte $8C\n    .word {pc_p}"
        sta_pcc_4 = f"    .byte $8D\n    .word {pc_c}"
        sty_pcc_34 = (f"    .byte $8C\n    .word {pc_c}" if shift_1c else f"    STY {pc_c}")

        if mapper_kind == "mmc5_dual":
            if not has_chr:
                p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$9F
    BEQ @arm
{_pad_safe(7)}    JMP {cdly_p}
@arm:
    LDA #<p3_bank_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_bank_{R}:
    INX
    CPX #($80 + END_BANK_L + 1)
    BEQ @end
    STX $5114
    LDA #$80
{sta_pg_4}
{sty_pc_34}
    JMP {cdly_p}
@end:
    JMP PlayOver
"""
                p4_body = ""
            else:
                stx_11_34 = ("    .byte $8E, $11, $00" if shift_1c else "    STX $11")
                p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$9F
    BEQ @arm
{_pad_safe(7)}    JMP {cdly_p}
@arm:
    LDA #<p3_bank_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_bank_{R}:
    INX
    STX $5114
    CPX #$FE
    BEQ @last_bnk
    LDA #$80
{sta_pg_34}
{sty_pc_4}
    JMP {cdly_p}
@last_bnk:
    LDA #$80
    STA {pg_sym}
{sta_pc_34}
    JMP {cdly_p}
.pad $0380
p3_last_wait_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$9A
    BEQ @arm_pre
{_pad_safe(7)}    JMP {cdly_p}
@arm_pre:
    LDA #<p3_pre1_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_pre1_{R}:
    INC {pg_sym}
    STY $2001
    STY $12
    LDA #<p3_pre2_{R}
{sta_pc_34}
    NOP
    JMP {cdly_p}
p3_pre2_{R}:
    INC {pg_sym}
    STY $5130
    STY $14
    LDA #<p3_pre3_{R}
{sta_pc_34}
    NOP
    JMP {cdly_p}
p3_pre3_{R}:
    INC {pg_sym}
    LDX #$02
    STX $5123
    LDA #<p3_pre4_{R}
    STA {pc_p}
{_pad_safe(3 + s1)}    JMP {cdly_p}
p3_pre4_{R}:
    INC {pg_sym}
    BIT $2002
    STY $2006
    LDA #<p3_pre5_{R}
{sta_pc_45}
    JMP {cdly_p}
p3_pre5_{R}:
    INC {pg_sym}
    STY $2006
    LDA $2007
    LDA #<p3_to_chr_{R}
{sta_pc_45}
    JMP {cdly_p}
p3_to_chr_{R}:
    LDA #<ram_loop_chr_{R}
    STA {nj_sym}
{_pad_safe(14 + s1)}    JMP {cdly_c}
"""
                p4_body = f"""p4_normal_{R}:
    INC $14
{lda_14_34}
    CMP #$0B
    BEQ @arm
{_pad_safe(7)}    JMP {cdly_c}
@arm:
    LDA #<p4_p1_{R}
{sta_pcc_4}
    JMP {cdly_c}
p4_p1_{R}:
    INX
{stx_11_34}
    BEQ @hi
    LDA #<p4_p1_nop_{R}
    STA {pc_c}
{_pad_safe(7)}    JMP {cdly_c}
@hi:
    INC $12
    LDA #<p4_p1b_{R}
{sta_pcc_4}
    JMP {cdly_c}
p4_p1_nop_{R}:
    LDA #<p4_p2_{R}
    STA {pc_c}
{_pad_safe(14 + s1)}    JMP {cdly_c}
p4_p1b_{R}:
    LDA $12
    STA $5130
    LDA #<p4_p2_{R}
    STA {pc_c}
{_pad_safe(7 + s1)}    JMP {cdly_c}
p4_p2_{R}:
    STY $14
    CPX #CHR_STOP_L
    BEQ @chk_h
    LDA #<p4_arm_{R}
    STA {pc_c}
{_pad_safe(7 + s1)}    JMP {cdly_c}
@chk_h:
    LDA #<p4_chk_h_{R}
    STA {pc_c}
{_pad_safe(6 + s1)}    JMP {cdly_c}
p4_arm_{R}:
    LDA #<do_chr_bank_{R}
    STA {pc_c}
{_pad_safe(14 + s1)}    JMP {cdly_c}
p4_chk_h_{R}:
    LDA $12
    CMP #CHR_STOP_H
    BEQ @end
    LDA #<do_chr_bank_{R}
    STA {pc_c}
{_pad_safe(7 + s1)}    JMP {cdly_c}
@end:
    LDA #<p4_end_{R}
    STA {pc_c}
{_pad_safe(6 + s1)}    JMP {cdly_c}
do_chr_bank_{R}:
    STX $5123
    STY $2006
    STY $2006
    LDA $2007
{sty_pcc_34}
    JMP {cdly_c}
p4_end_{R}:
    JMP PlayOver
"""
        elif mapper_kind == "m551_dual":
            if not has_chr:
                p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$F9
    BEQ @arm
{_pad_safe(7)}    JMP {cdly_p}
@arm:
    LDA #<p3_p1_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_p1_{R}:
    INC {pg_sym}
    INC $11
    LDA #<p3_p2_{R}
    STA {pc_p}
{_pad_safe(4 + s1)}    JMP {cdly_p}
p3_p2_{R}:
    INC {pg_sym}
    LDA $11
    LSR A
    LSR A
    TAX
    LDA #<p3_p3_{R}
{sta_pc_34}
    JMP {cdly_p}
p3_p3_{R}:
    INC {pg_sym}
{lda_11_34}
    AND #$03
    STA $14
    LDA #<p3_p3b_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_p3b_{R}:
    INC {pg_sym}
    ASL $14
    LDA #<p3_p4_{R}
    STA {pc_p}
{_pad_safe(4 + s1)}    JMP {cdly_p}
p3_p4_{R}:
    INC {pg_sym}
{lda_11_34}
    CMP #END_BANK
    BEQ @end
    LDA #<do_prg_bank_{R}
    STA {pc_p}
{_pad_safe(2)}    JMP {cdly_p}
@end:
    LDA #<p3_end_{R}
{sta_pc_4}
    JMP {cdly_p}
do_prg_bank_{R}:
    STX $4802
    LDA $14
    STA $4801
    LDA #$80
    STA {pg_sym}
{sty_pc_34}
    JMP {cdly_p}
p3_end_{R}:
    JMP PlayOver
"""
                p4_body = ""
            else:
                p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$F8
    BEQ @arm
{_pad_safe(7)}    JMP {cdly_p}
@arm:
    LDA #<p3_p1_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_p1_{R}:
    INC {pg_sym}
    INC $11
    LDA #<p3_p1_chk_{R}
    STA {pc_p}
{_pad_safe(4 + s1)}    JMP {cdly_p}
p3_p1_chk_{R}:
    INC {pg_sym}
{lda_11_34}
    CMP #END_BANK
    BEQ @end_bnk
    LDA #<p3_p2_{R}
    STA {pc_p}
    NOP
    JMP {cdly_p}
@end_bnk:
    LDA #<p3_pre1_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_p2_{R}:
    INC {pg_sym}
    LDA $11
    LSR A
    LSR A
    TAX
    LDA #<p3_p3_{R}
{sta_pc_34}
    JMP {cdly_p}
p3_p3_{R}:
    INC {pg_sym}
{lda_11_34}
    AND #$03
    STA $14
    LDA #<p3_p3b_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_p3b_{R}:
    INC {pg_sym}
    ASL $14
    LDA #<p3_p4_{R}
    STA {pc_p}
{_pad_safe(4 + s1)}    JMP {cdly_p}
p3_p4_{R}:
    INC {pg_sym}
    LDA #<do_prg_bank_{R}
    STA {pc_p}
{_pad_safe(9 + s1)}    JMP {cdly_p}
do_prg_bank_{R}:
    STX $4802
    LDA $14
    STA $4801
    LDA #$80
    STA {pg_sym}
{sty_pc_34}
    JMP {cdly_p}
p3_pre1_{R}:
    INC {pg_sym}
    STY $2001
    STY $14
    LDA #<p3_pre2_{R}
{sta_pc_34}
    NOP
    JMP {cdly_p}
p3_pre2_{R}:
    INC {pg_sym}
    LDX #$01
    STX $4803
    LDA #<p3_pre3_{R}
    STA {pc_p}
{_pad_safe(3 + s1)}    JMP {cdly_p}
p3_pre3_{R}:
    INC {pg_sym}
    BIT $2002
    STY $2006
    LDA #<p3_pre4_{R}
{sta_pc_45}
    JMP {cdly_p}
p3_pre4_{R}:
    INC {pg_sym}
    STY $2006
    LDA $2007
    LDA #<p3_to_chr_{R}
{sta_pc_45}
    JMP {cdly_p}
p3_to_chr_{R}:
    LDA #<ram_loop_chr_{R}
    STA {nj_sym}
{_pad_safe(14 + s1)}    JMP {cdly_c}
"""
                p4_body = f"""p4_normal_{R}:
    INC $14
{lda_14_34}
    CMP #$1E
    BEQ @arm
{_pad_safe(7)}    JMP {cdly_c}
@arm:
    LDA #<p4_prep_{R}
{sta_pcc_4}
    JMP {cdly_c}
p4_prep_{R}:
    STY $14
    INX
    CPX #CHR_END_BANK
    BEQ @end
    LDA #<do_chr_bank_{R}
    STA {pc_c}
{_pad_safe(5 + s1)}    JMP {cdly_c}
@end:
    LDA #<p4_end_{R}
    STA {pc_c}
{_pad_safe(4 + s1)}    JMP {cdly_c}
do_chr_bank_{R}:
    STX $4803
    STY $2006
    STY $2006
    LDA $2007
{sty_pcc_34}
    JMP {cdly_c}
p4_end_{R}:
    JMP PlayOver
"""
        elif mapper_kind == "m682_dual":
            lda_12_34 = ("    .byte $AD, $12, $00" if shift_1c else "    LDA $12")
            if not has_chr:
                p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$BA
    BEQ @arm
{_pad_safe(7)}    JMP {cdly_p}
@arm:
    LDA #<p3_p1_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_p1_{R}:
    INC {pg_sym}
    INC $11
    BEQ @bg
    LDA #<p3_p1_sm1_{R}
    STA {pc_p}
{_pad_safe(2 + s1)}    JMP {cdly_p}
@bg:
    LDA #<p3_p1_bg1_{R}
{sta_pc_45}
    JMP {cdly_p}
p3_p1_sm1_{R}:
    INC {pg_sym}
    LDA #<do_prg_sm_{R}
    STA $13
    LDA #<p3_p1_sm2_{R}
    STA {pc_p}
{_pad_safe(4 + s1)}    JMP {cdly_p}
p3_p1_sm2_{R}:
    INC {pg_sym}
    LDA #<p3_p2_{R}
    STA {pc_p}
{_pad_safe(9 + s1)}    JMP {cdly_p}
p3_p1_bg1_{R}:
    INC {pg_sym}
    INC $12
    LDA #<p3_p1_bg2_{R}
    STA {pc_p}
{_pad_safe(4 + s1)}    JMP {cdly_p}
p3_p1_bg2_{R}:
    INC {pg_sym}
    LDA #<do_prg_bg_{R}
    STA $13
    LDA #<p3_p2_{R}
    STA {pc_p}
{_pad_safe(4 + s1)}    JMP {cdly_p}
p3_p2_{R}:
    INC {pg_sym}
{lda_11_34}
    CMP #PRG_STOP_L
    BEQ @chk_h
    LDA #<p3_arm_{R}
    STA {pc_p}
    NOP
    JMP {cdly_p}
@chk_h:
    LDA #<p3_chk_h_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_arm_{R}:
    INC {pg_sym}
    LDA $13
    STA {pc_p}
{_pad_safe(8 + s1)}    JMP {cdly_p}
p3_chk_h_{R}:
    INC {pg_sym}
{lda_12_34}
    CMP #PRG_STOP_H
    BEQ @end
    LDA $13
{sta_pc_34}
    JMP {cdly_p}
@end:
    LDA #<p3_end_{R}
{sta_pc_34}
    JMP {cdly_p}
do_prg_sm_{R}:
    LDA $11
    STA $4118
    LDA #$80
    STA {pg_sym}
    STY {pc_p}
{_pad_safe(4 + s1)}    JMP {cdly_p}
do_prg_bg_{R}:
    STY $4118
    LDA $12
    STA $4108
    LDA #$80
    STA {pg_sym}
{sty_pc_34}
    JMP {cdly_p}
p3_end_{R}:
    JMP PlayOver
"""
                p4_body = ""
            else:
                p3_body = f"""p3_normal_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$B6
    BEQ @arm
    PHA
    PLA
    JMP {cdly_p}
@arm:
    LDA #<p3_p1_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_p1_{R}:
    INC {pg_sym}
    INC $11
    BEQ @bg
    LDA #<p3_chk_l_{R}
    STA {pc_p}
{_pad_safe(2 + s1)}    JMP {cdly_p}
@bg:
    LDA #<p3_bg_inc_{R}
{sta_pc_45}
    JMP {cdly_p}
p3_bg_inc_{R}:
    INC {pg_sym}
    INC $12
    LDA #<p3_wait_bg_{R}
    STA {pc_p}
{_pad_safe(4 + s1)}    JMP {cdly_p}
p3_wait_bg_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$BF
    BEQ @arm_bg
    PHA
    PLA
    JMP {cdly_p}
@arm_bg:
    LDA #<do_prg_bg_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_chk_l_{R}:
    INC {pg_sym}
{lda_11_34}
    CMP #PRG_STOP_L
    BEQ @chk_h
    LDA #<p3_wait_sm_{R}
    STA {pc_p}
    NOP
    JMP {cdly_p}
@chk_h:
    LDA #<p3_chk_h_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_chk_h_{R}:
    INC {pg_sym}
{lda_12_34}
    CMP #PRG_STOP_H
    BEQ @go_chr
    LDA #<p3_wait_sm_{R}
    STA {pc_p}
    NOP
    JMP {cdly_p}
@go_chr:
    LDA #<p3_pre1_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_wait_sm_{R}:
    INC {pg_sym}
{lda_pg_34}
    CMP #$BF
    BEQ @arm_sm
    PHA
    PLA
    JMP {cdly_p}
@arm_sm:
    LDA #<do_prg_sm_{R}
{sta_pc_4}
    JMP {cdly_p}
p3_pre1_{R}:
    INC {pg_sym}
    STY $2001
    STY $14
    LDA #<p3_pre2_{R}
{sta_pc_34}
    NOP
    JMP {cdly_p}
p3_pre2_{R}:
    INC {pg_sym}
    STY $4130
    STY $12
    LDA #<p3_go_chr_{R}
{sta_pc_34}
    NOP
    JMP {cdly_p}
p3_go_chr_{R}:
    INC {pg_sym}
    LDA #$04
    STA {pc_p}+1
    LDA #<p3_pre3_{R}
    STA {pc_p}
{_pad_safe(4 + s1)}    JMP {cdly_p}
do_prg_sm_{R}:
    LDA $11
    STA $4118
    LDA #$80
    STA {pg_sym}
    STY {pc_p}
{_pad_safe(4 + s1)}    JMP {cdly_p}
do_prg_bg_{R}:
    STY $4118
    LDA $12
    STA $4108
    LDA #$80
    STA {pg_sym}
{sty_pc_34}
    JMP {cdly_p}
"""
                p4_body = f"""p4_normal_{R}:
    INC $14
{lda_14_34}
    CMP #$1B
    BEQ @arm
    PHA
    PLA
    JMP {cdly_c}
@arm:
    LDA #<p4_p1_{R}
{sta_pcc_4}
    JMP {cdly_c}
p4_p1_{R}:
    INX
    BEQ @hi
    LDA #<p4_p1_nop_{R}
    STA {pc_c}
    PHA
    PLA
{_pad_safe(3 + s1)}    JMP {cdly_c}
@hi:
    LDA #<p4_p1b_{R}
    STA {pc_c}
    PHA
    PLA
{_pad_safe(2 + s1)}    JMP {cdly_c}
p4_p1_nop_{R}:
    LDA #<do_chr_bank_sm_{R}
    STA $13
    LDA #<p4_p2_{R}
    STA {pc_c}
    PHA
    PLA
{_pad_safe(2 + s1)}    JMP {cdly_c}
p4_p1b_{R}:
    INC $12
    LDA #<do_chr_bank_bg_{R}
    STA $13
    LDA #<p4_p2_{R}
    STA {pc_c}
{_pad_safe(4 + s1)}    JMP {cdly_c}
p4_p2_{R}:
    STY $14
    CPX #CHR_STOP_L
    BEQ @chk_h
    LDA #<p4_arm_{R}
    STA {pc_c}
{_pad_safe(7 + s1)}    JMP {cdly_c}
@chk_h:
    LDA #<p4_chk_h_{R}
    STA {pc_c}
{_pad_safe(6 + s1)}    JMP {cdly_c}
p4_arm_{R}:
    LDA $13
    STA {pc_c}
    PHA
    PLA
{_pad_safe(6 + s1)}    JMP {cdly_c}
p4_chk_h_{R}:
    LDA $12
    CMP #CHR_STOP_H
    BEQ @end
    LDA $13
    STA {pc_c}
{_pad_safe(6 + s1)}    JMP {cdly_c}
@end:
    LDA #<p4_end_{R}
    STA {pc_c}
{_pad_safe(6 + s1)}    JMP {cdly_c}
do_chr_bank_bg_{R}:
    LDA $12
    STA $4130
do_chr_bank_sm_{R}:
    STX $4140
    STY $2006
    STY $2006
    LDA $2007
{sty_pcc_34}
    JMP {cdly_c}
p4_end_{R}:
    JMP PlayOver
p3_pre3_{R}:
    INC {pg_sym}
    LDX #$01
    STX $4140
    LDA #<p3_pre4_{R}
    STA {pc_p}
{_pad_safe(3 + s1)}    JMP {cdly_p}
p3_pre4_{R}:
    INC {pg_sym}
    BIT $2002
    STY $2006
    LDA #<p3_pre5_{R}
{sta_pc_45}
    JMP {cdly_p}
p3_pre5_{R}:
    INC {pg_sym}
    STY $2006
    LDA $2007
    LDA #<p3_to_chr_{R}
{sta_pc_45}
    JMP {cdly_p}
p3_to_chr_{R}:
    LDA #<ram_loop_chr_{R}
    STA {nj_sym}
{_pad_safe(14 + s1)}    JMP {cdly_c}
"""
        else:
            raise ValueError(f"Unknown dual mapper_kind: {mapper_kind}")

        p3_code = f"""
{R}_p3_rom:
.base $0300
{p3_body}.pad $0400
.base {R}_p3_rom + $100
"""
        p4_code = f"""
{R}_p4_rom:
.base $0400
{p4_body}.pad $0500
.base {R}_p4_rom + $100
"""
        all_blocks.append(zp_code + p3_code + p4_code)

    return "\n".join(all_blocks)

class NESCompilerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("FC 音乐 ROM 极速编译工具 (0爆音等时PCM & 硬件DPCM)")
        self.root.minsize(850, 600)

        self.style = ttk.Style()
        self.style.configure(".", font=("宋体", 10))
        self.style.configure("Title.TLabel", font=("宋体", 14, "bold"), foreground="#2c3e50")
        self.style.configure("TLabelframe.Label", font=("宋体", 10, "bold"))
        self.style.configure("Small.TLabel", font=("宋体", 9), foreground="gray")

        if getattr(sys, 'frozen', False):
            self.base_dir = os.path.dirname(sys.executable)
        else:
            self.base_dir = os.path.dirname(os.path.abspath(__file__))

        self.src_dir = os.path.join(self.base_dir, "src")

        self.audio_file = ""
        self.audio_duration_seconds = 0
        self.actual_rom_seconds = 0

        self.ffmpeg_path = self.find_tool("ffmpeg")
        self.asm6f_path = self.find_tool("asm6f")

        self.m268_size_map = {
            "M268_7BPCM_4MB": 4096 * 1024,
            "M268_7BPCM_6MB": 6144 * 1024,
            "M268_7BPCM_7.7MB": 7884 * 1024,
            "M268_7BPCM_8MB": 8192 * 1024,
            "M268_7BPCM_16MB": 16384 * 1024,
            "M268_7BPCM_32MB": 32768 * 1024,
            "M268_DPCM_4MB": 4096 * 1024,
            "M268_DPCM_6MB": 6144 * 1024,
            "M268_DPCM_7.5MB": 7680 * 1024,
            "M268_DPCM_8MB": 8192 * 1024,
            "M268_DPCM_16MB": 16384 * 1024,
            "M268_DPCM_32MB": 32768 * 1024
        }

        self.m342_bank_map = {
            "M342_7BPCM_7.7MB": 493,
            "M342_7BPCM_8MB": 512, "M342_7BPCM_16MB": 1024, "M342_7BPCM_32MB": 2048,
            "M342_7BPCM_64MB": 4096, "M342_7BPCM_96MB": 6144, "M342_7BPCM_128MB": 8192
        }

        self.m342_dpcm_superbank_map = {
            "M342_DPCM_4MB": 8,
            "M342_DPCM_7.5MB": 15,
            "M342_DPCM_8MB": 16,
            "M342_DPCM_16MB": 32,
            "M342_DPCM_32MB": 64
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

    def validate_name_input(self, text):
        return sum(1 if ord(c) < 128 else 2 for c in text) <= 20

    def validate_artist_input(self, text):
        return sum(1 if ord(c) < 128 else 2 for c in text) <= 20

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
                        if e <= 63:
                            byte4 = (e << 2) | m
                            return byte4, 0x0F
            return 0xFF, 0x0F

    def create_widgets(self):
        main_frame = ttk.Frame(self.root)
        main_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=15)

        title_label = ttk.Label(main_frame, text="FC 音乐 ROM 极速编译工具", style="Title.TLabel")
        title_label.pack(pady=(0, 15))

        file_frame = ttk.LabelFrame(main_frame, text="文件选择与编码参数", padding="10")
        file_frame.pack(fill=tk.X, pady=(0, 10))
        file_frame.columnconfigure(1, weight=1)

        ttk.Label(file_frame, text="输入音频:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.audio_entry = ttk.Entry(file_frame)
        self.audio_entry.grid(row=0, column=1, padx=5, pady=5, sticky="ew")
        ttk.Button(file_frame, text="浏览...", command=self.browse_audio_file, width=10).grid(row=0, column=2, padx=(5, 0))

        ttk.Label(file_frame, text="编码参数:").grid(row=1, column=0, sticky=tk.W, pady=5)
        param_container = ttk.Frame(file_frame)
        param_container.grid(row=1, column=1, columnspan=2, sticky=tk.W, padx=5, pady=5)

        ttk.Label(param_container, text="ROM类型:").pack(side=tk.LEFT)
        self.rom_type_var = tk.StringVar(value="M268_7BPCM_7.7MB")

        rom_options = list(self.m268_size_map.keys()) + list(self.m342_bank_map.keys()) + list(self.m342_dpcm_superbank_map.keys()) + [
            "M682_7BPCM_15MB", "M551_7BPCM_6MB", "M551_7BPCM_4MB", "M159_7BPCM_4MB",
            "MMC5_7BPCM_2MB", "MMC5_7BPCM_3MB", "MMC5_8BPCM_2MB", "MMC5_8BPCM_3MB",
            "MMC5_DPCM_1MB", "MMC3_DPCM_512KB", "MMC3_DPCM_1MB", "MMC3_DPCM_2MB",
            "MMC3_7BPCM_512KB", "MMC3_7BPCM_1MB", "MMC3_7BPCM_2MB"
        ]

        self.rom_combo = ttk.Combobox(param_container, textvariable=self.rom_type_var, values=rom_options, width=19, state="readonly")
        self.rom_combo.pack(side=tk.LEFT, padx=(2, 10))
        self.rom_combo.bind("<<ComboboxSelected>>", self.on_rom_type_changed)

        self.rate_label_var = tk.StringVar(value="硬件采样率:")
        ttk.Label(param_container, textvariable=self.rate_label_var).pack(side=tk.LEFT)

        self.bitrate_var = tk.StringVar(value=PCM_FREQS[12])
        self.bitrate_combo = ttk.Combobox(param_container, textvariable=self.bitrate_var, values=PCM_FREQS, width=8, state="readonly")
        self.bitrate_combo.pack(side=tk.LEFT, padx=(2, 2))
        self.bitrate_combo.bind("<<ComboboxSelected>>", self.on_bitrate_changed)

        self.rate_unit_var = tk.StringVar(value="Hz")
        ttk.Label(param_container, textvariable=self.rate_unit_var, width=6).pack(side=tk.LEFT, padx=(0, 10))

        ttk.Label(param_container, text="声道模式:").pack(side=tk.LEFT)
        self.channel_mode_var = tk.StringVar(value="复合单声道")
        self.channel_combo = ttk.Combobox(param_container, textvariable=self.channel_mode_var, values=["复合单声道", "仅左声道", "仅右声道"], width=9, state="readonly")
        self.channel_combo.pack(side=tk.LEFT, padx=(2, 10))

        self.auto_calc_btn = ttk.Button(param_container, text="自动计算最佳频率", command=self.auto_calculate_bitrate, width=15)
        self.auto_calc_btn.pack(side=tk.LEFT, padx=(20, 0))

        song_frame = ttk.LabelFrame(main_frame, text="歌曲屏幕信息", padding="10")
        song_frame.pack(fill=tk.X, pady=(0, 15))
        song_frame.columnconfigure(1, weight=1)

        vcmd_name = (self.root.register(self.validate_name_input), '%P')
        vcmd_artist = (self.root.register(self.validate_artist_input), '%P')

        ttk.Label(song_frame, text="歌曲名称:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.song_name_var = tk.StringVar(value="")
        self.name_entry = ttk.Entry(song_frame, textvariable=self.song_name_var, validate="key", validatecommand=vcmd_name)
        self.name_entry.grid(row=0, column=1, padx=5, pady=5, sticky="ew")
        ttk.Label(song_frame, text="Max 20 字节", style="Small.TLabel").grid(row=0, column=2, sticky=tk.W)

        ttk.Label(song_frame, text="艺术家:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.artist_var = tk.StringVar(value="")
        self.artist_entry = ttk.Entry(song_frame, textvariable=self.artist_var, validate="key", validatecommand=vcmd_artist)
        self.artist_entry.grid(row=1, column=1, padx=5, pady=5, sticky="ew")
        ttk.Label(song_frame, text="Max 20 字节", style="Small.TLabel").grid(row=1, column=2, sticky=tk.W)

        ttk.Label(song_frame, text="实际播放时长:").grid(row=2, column=0, sticky=tk.W, pady=5)
        self.duration_var = tk.StringVar(value="00:00")
        dur_entry = ttk.Entry(song_frame, textvariable=self.duration_var, state="readonly")
        dur_entry.grid(row=2, column=1, padx=5, pady=5, sticky="ew")
        ttk.Label(song_frame, text="自动计算截断", style="Small.TLabel").grid(row=2, column=2, sticky=tk.W)

        action_frame = ttk.Frame(main_frame)
        action_frame.pack(fill=tk.X, pady=(0, 5))

        self.auto_clean_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(action_frame, text="编译完成后自动清理临时文件", variable=self.auto_clean_var).pack(side=tk.LEFT)

        self.compile_btn = ttk.Button(action_frame, text="一键转换并生成 NES", command=self.start_compilation, width=25)
        self.compile_btn.pack(side=tk.RIGHT)

        log_frame = ttk.LabelFrame(main_frame, text="操作日志", padding="5")
        log_frame.pack(fill=tk.BOTH, expand=True)

        self.log_text = scrolledtext.ScrolledText(log_frame, wrap=tk.WORD, font=("宋体", 9))
        self.log_text.pack(fill=tk.BOTH, expand=True)
        self.log_text.tag_config("info", foreground="black")
        self.log_text.tag_config("success", foreground="green")
        self.log_text.tag_config("error", foreground="red")

    def on_rom_type_changed(self, event=None):
        if "DPCM" in self.rom_type_var.get():
            self.rate_label_var.set("采样率等级:")
            self.bitrate_combo['values'] = [str(i) for i in range(16)]
            self.rate_unit_var.set("级")
            if int(self.bitrate_var.get()) > 15:
                self.bitrate_var.set("15")
        else:
            self.rate_label_var.set("硬件采样率:")
            self.bitrate_combo['values'] = PCM_FREQS
            self.rate_unit_var.set("Hz")
            if int(self.bitrate_var.get()) < 32:
                self.bitrate_var.set(PCM_FREQS[12])
        self.auto_calculate_bitrate()

    def on_bitrate_changed(self, event=None):
        self.calculate_actual_duration()

    def check_environment(self):
        self.log_message("==== 环境自检 ====", "info")
        if not os.path.exists(self.src_dir):
            self.log_message("❌ 未找到 src 文件夹！", "error")
        else:
            self.log_message("✅ 资源目录 (src) 已定位", "success")

        try:
            subprocess.run([self.ffmpeg_path, "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
            self.log_message("✅ FFmpeg 工具已就绪", "success")
        except:
            self.log_message("❌ 未找到 FFmpeg！", "error")
        self.log_message("=" * 18, "info")

    def log_message(self, message, tag="info"):
        self.log_text.insert(tk.END, message + "\n", tag)
        self.log_text.see(tk.END)

    def browse_audio_file(self):
        file = filedialog.askopenfilename(title="选择音频文件", filetypes=[("音频文件", "*.mp3 *.wav *.flac *.m4a *.ogg"), ("All", "*.*")])
        if file:
            self.audio_file = os.path.normpath(file)
            self.audio_entry.delete(0, tk.END)
            self.audio_entry.insert(0, self.audio_file)
            self.fetch_audio_info(self.audio_file)

            base_name = os.path.basename(self.audio_file)
            file_name_no_ext = os.path.splitext(base_name)[0]

            if " - " in file_name_no_ext:
                parts = file_name_no_ext.split(" - ", 1)
                artist_raw, song_raw = parts[0].strip(), parts[1].strip()
            elif "-" in file_name_no_ext:
                parts = file_name_no_ext.split("-", 1)
                artist_raw, song_raw = parts[0].strip(), parts[1].strip()
            else:
                artist_raw, song_raw = "未知歌手", file_name_no_ext.strip()

            def safe_truncate(text, max_bytes=20):
                result = ""
                current_bytes = 0
                for char in text:
                    char_bytes = 1 if ord(char) < 128 else 2
                    if current_bytes + char_bytes > max_bytes:
                        break
                    result += char
                    current_bytes += char_bytes
                return result

            self.artist_var.set(safe_truncate(artist_raw))
            self.song_name_var.set(safe_truncate(song_raw))

    def fetch_audio_info(self, file_path):
        try:
            process = subprocess.Popen([self.ffmpeg_path, '-i', file_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
            _, stderr = process.communicate()
            output = stderr.decode('utf-8', errors='ignore')
            match = re.search(r'Duration:\s*(\d+):(\d+):(\d+\.\d+)', output)
            if match:
                h, m, s = match.groups()
                self.audio_duration_seconds = int(h) * 3600 + int(m) * 60 + float(s)
                self.auto_calculate_bitrate()
        except Exception as e:
            self.log_message(f"获取时长出错: {e}", "error")

    def calculate_max_audio_banks(self, target_bytes):
        total_8k_banks = target_bytes // 8192
        max_audio_banks = 0
        blocks = math.ceil(total_8k_banks / 64)
        for block_idx in range(blocks):
            banks_in_this_block = min(64, total_8k_banks - block_idx * 64)
            max_audio_banks += max(0, banks_in_this_block - 1)
        return max_audio_banks

    def auto_calculate_bitrate(self):
        if self.audio_duration_seconds <= 0: return
        rom_type = self.rom_type_var.get()

        if "M342" in rom_type and "7BPCM" in rom_type:
            target_banks = self.m342_bank_map[rom_type]
            max_audio_banks = target_banks - 8
            max_kb = max_audio_banks * 16
            optimal = int(((max_kb * 8) / self.audio_duration_seconds) // 8) * 8
            best_kbps = max(32, min(352, optimal))
            best_hz = PCM_FREQS[(best_kbps - 32) // 8]
            self.bitrate_var.set(best_hz)
            self.log_message(f"智能分析：M342 7BIT PCM 物理对齐建议采用 {best_hz} Hz")

        elif "M268" in rom_type and "PCM" in rom_type and "DPCM" not in rom_type:
            target_bytes = self.m268_size_map[rom_type]
            max_audio_banks = self.calculate_max_audio_banks(target_bytes)
            max_kb = (max_audio_banks * 8192) / 1024
            optimal = int(((max_kb * 8) / self.audio_duration_seconds) // 8) * 8
            best_kbps = max(32, min(352, optimal))
            best_hz = PCM_FREQS[(best_kbps - 32) // 8]
            self.bitrate_var.set(best_hz)
            self.log_message(f"智能分析：M268 7BIT PCM 物理对齐建议采用 {best_hz} Hz")

        elif "DPCM" in rom_type:
            if "M342" in rom_type:
                target_superbanks = self.m342_dpcm_superbank_map[rom_type]
                max_bits = target_superbanks * 62 * 8162 * 8
            elif "M268" in rom_type:
                target_bytes = self.m268_size_map[rom_type]
                max_audio_banks = self.calculate_max_audio_banks(target_bytes)
                max_bits = max_audio_banks * 8162 * 8
            elif "MMC3" in rom_type:
                if "512KB" in rom_type: max_banks = 63
                elif "1MB" in rom_type: max_banks = 127
                else: max_banks = 255
                max_bits = max_banks * 8162 * 8
            else:
                max_bits = 127 * 8162 * 8

            max_freq = max_bits / self.audio_duration_seconds
            best_idx = 0
            for i, freq in enumerate(DPCM_FREQS):
                if freq <= max_freq: best_idx = i
                else: break
            self.bitrate_var.set(str(best_idx))
            self.log_message(f"智能分析：DPCM {DPCM_FREQS[best_idx]/1000:.2f}kHz，该容量极限支持 {max_bits/DPCM_FREQS[best_idx]:.1f}s")
        else:
            if "M682" in rom_type: max_kb = 15320
            elif "M551_7BPCM_6MB" in rom_type: max_kb = 6072
            elif "M551_7BPCM_4MB" in rom_type: max_kb = 4032
            elif "M159" in rom_type: max_kb = 4080
            elif "3MB" in rom_type: max_kb = 3048
            elif "MMC3_7BPCM" in rom_type:
                if "512KB" in rom_type: max_kb = 504
                elif "1MB" in rom_type: max_kb = 1016
                else: max_kb = 2040
            else: max_kb = 2032

            optimal = int(((max_kb * 8) / self.audio_duration_seconds) // 8) * 8
            best_kbps = max(32, min(352, optimal))
            best_hz = PCM_FREQS[(best_kbps - 32) // 8]
            self.bitrate_var.set(best_hz)
            self.log_message(f"智能分析：PCM 物理对齐建议采用 {best_hz} Hz")

        self.calculate_actual_duration()

    def calculate_actual_duration(self):
        if self.audio_duration_seconds <= 0:
            self.duration_var.set("00:00")
            return

        rom_type = self.rom_type_var.get()
        rate_val = int(self.bitrate_var.get())

        if "M342" in rom_type and "7BPCM" in rom_type:
            target_banks = self.m342_bank_map[rom_type]
            max_bytes = (target_banks - 8) * 16384
            actual_sec = min(self.audio_duration_seconds * rate_val, max_bytes) / rate_val

        elif "M268" in rom_type and "DPCM" not in rom_type:
            target_bytes = self.m268_size_map[rom_type]
            max_bytes = self.calculate_max_audio_banks(target_bytes) * 8192
            actual_sec = min(self.audio_duration_seconds * rate_val, max_bytes) / rate_val

        elif "DPCM" in rom_type:
            freq_hz = DPCM_FREQS[rate_val]
            dpcm_bytes = (self.audio_duration_seconds * freq_hz) / 8

            if "M342" in rom_type:
                max_banks = (self.m342_dpcm_superbank_map[rom_type] - 1) * 62
            elif "M268" in rom_type:
                max_banks = self.calculate_max_audio_banks(self.m268_size_map[rom_type])
            elif "MMC3" in rom_type:
                if "512KB" in rom_type: max_banks = 63
                elif "1MB" in rom_type: max_banks = 127
                else: max_banks = 255
            else:
                max_banks = 127

            actual_banks = max(1, min(max_banks, int((dpcm_bytes + 8161) // 8162)))
            actual_sec = (actual_banks * 8162 * 8) / freq_hz
        else:
            if "M682" in rom_type: max_bytes = 478 * 16384 + 959 * 8192
            elif "M551_7BPCM_6MB" in rom_type: max_bytes = 127 * 32512 + 255 * 8192
            elif "M551_7BPCM_4MB" in rom_type: max_bytes = 127 * 32512
            elif "M159" in rom_type: max_bytes = 4080 * 1024
            elif "3MB" in rom_type: max_bytes = 3121152
            elif "MMC3_7BPCM" in rom_type:
                if "512KB" in rom_type: max_bytes = 504 * 1024
                elif "1MB" in rom_type: max_bytes = 1016 * 1024
                else: max_bytes = 2040 * 1024
            else: max_bytes = 2080768

            actual_sec = min(self.audio_duration_seconds * rate_val, max_bytes) / rate_val

        self.actual_rom_seconds = actual_sec
        hh = int(actual_sec // 3600)
        mm = int((actual_sec % 3600) // 60)
        ss = int(actual_sec % 60)
        total_mm = int(actual_sec // 60)
        self.duration_var.set(f"{hh:02d}:{mm:02d}:{ss:02d}" if hh > 0 else f"{total_mm:02d}:{ss:02d}")

    def start_compilation(self):
        audio_path = self.audio_entry.get().strip()
        if not os.path.exists(audio_path):
            messagebox.showerror("错误", "输入音频文件不存在！")
            return

        song_name = self.song_name_var.get()
        artist_name = self.artist_var.get()

        song_bytes = sum(1 if ord(c) < 128 else 2 for c in song_name)
        artist_bytes = sum(1 if ord(c) < 128 else 2 for c in artist_name)

        if song_bytes > 20:
            messagebox.showerror("错误", f"歌曲名称过长！当前字节：{song_bytes} / 最大允许：20")
            return
        if artist_bytes > 20:
            messagebox.showerror("错误", f"艺术家名称过长！当前字节：{artist_bytes} / 最大允许：20")
            return

        self.compile_btn.config(state="disabled", text="正在处理中...")
        thread = threading.Thread(target=self.do_compilation, args=(audio_path,), daemon=True)
        thread.start()

    def generate_ui_assets(self, title, name, artist, duration, info):
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            raise Exception("请先安装图像库：在命令行执行 pip install pillow")

        font_path = os.path.join(self.src_dir, "font.otf")
        if not os.path.exists(font_path):
            raise Exception(f"未找到字体文件！请确保 {font_path} 存在。")

        font = ImageFont.truetype(font_path, 16)
        tiles = bytearray(16)
        char_map = {' ': [0, 0]}

        def get_tiles(char):
            if char in char_map: return char_map[char]

            is_ascii = ord(char) < 128
            w = 8 if is_ascii else 16
            img = Image.new('1', (w, 16), 0)
            draw = ImageDraw.Draw(img)

            if is_ascii:
                draw.text((0, 0), char, font=font, fill=1)
            else:
                try:
                    draw.text((0, 0), char, font=font, fill=1, anchor="la")
                except:
                    draw.text((0, 0), char, font=font, fill=1)

            pixels = img.load()
            t_ids = []
            for y_block in range(2):
                for x_block in range(w // 8):
                    tile = bytearray(16)
                    for y in range(8):
                        plane0 = 0
                        for x in range(8):
                            if pixels[x_block * 8 + x, y_block * 8 + y]:
                                plane0 |= (1 << (7 - x))
                        tile[y] = plane0
                    tiles.extend(tile)
                    t_ids.append((len(tiles) // 16) - 1)

            char_map[char] = t_ids
            return t_ids

        for d in "0123456789":
            get_tiles(d)

        screen = [[0] * 32 for _ in range(30)]

        def draw_text(x, y, text):
            curr_x = x
            for char in text:
                if char == ' ':
                    curr_x += 1
                    continue
                t_ids = get_tiles(char)
                if len(t_ids) == 2:
                    if curr_x < 32:
                        screen[y][curr_x] = t_ids[0]
                        screen[y + 1][curr_x] = t_ids[1]
                    curr_x += 1
                else:
                    if curr_x < 31:
                        screen[y][curr_x] = t_ids[0]
                        screen[y][curr_x + 1] = t_ids[1]
                        screen[y + 1][curr_x] = t_ids[2]
                        screen[y + 1][curr_x + 1] = t_ids[3]
                    curr_x += 2

        title_len = sum(1 if ord(c) < 128 else 2 for c in title)
        draw_text((32 - title_len) // 2, 3, title)
        draw_text((32 - 15) // 2, 6, "MADE BY YMLKING")
        draw_text((32 - 10) // 2, 9, "2026.07.02")
        draw_text(4, 16, "歌名: " + name)
        draw_text(4, 19, "歌手: " + artist)
        draw_text(4, 22, "时长: " + duration)
        draw_text(4, 25, "信息: " + info)

        with open(os.path.join(self.src_dir, "temp_screen.bin"), "wb") as f:
            for row in screen: f.write(bytearray(row))
            f.write(bytearray(64))

        if len(tiles) > 8192:
            raise Exception("UI 文字太多，生成的字模超过了 8KB 物理容量！")
        tiles.extend(b'\x00' * (8192 - len(tiles)))

        with open(os.path.join(self.src_dir, "temp_font.chr"), "wb") as f:
            f.write(tiles)

    def _run_pcm_ffmpeg(self, audio_path, sample_rate, channel_mode, out_path):
        cmd = [self.ffmpeg_path, "-y", "-i", audio_path, "-f", "u8", "-ar", str(sample_rate)]
        if channel_mode == "仅左声道":
            cmd.extend(["-af", f"pan=mono|c0=FL,{PCM_RESAMPLE_FILTER}"])
        elif channel_mode == "仅右声道":
            cmd.extend(["-af", f"pan=mono|c0=FR,{PCM_RESAMPLE_FILTER}"])
        else:
            cmd.extend(["-ac", "1", "-af", PCM_RESAMPLE_FILTER])
        cmd.append(out_path)
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW, check=True)

    def do_compilation(self, audio_path):
        try:
            rom_type = self.rom_type_var.get()
            channel_mode = self.channel_mode_var.get()

            is_dpcm = "DPCM" in rom_type
            is_8bpcm = "8BPCM" in rom_type
            rate_val = int(self.bitrate_var.get())
            dur_val = self.duration_var.get()

            if is_dpcm:
                freq_hz = DPCM_FREQS[rate_val]
                str_info = f"DPCM {freq_hz/1000:.2f}kHz"
                str_duration = f"00:00:00/{dur_val}" if len(dur_val.split(':')) == 3 else f"00:00/{dur_val}"
            else:
                str_info = f"8BIT {rate_val}Hz" if is_8bpcm else f"7BIT {rate_val}Hz"
                str_duration = dur_val

            mapper_name = rom_type.split('_')[0]
            cap_str = rom_type.split('_')[-1]
            type_str = "DPCM" if is_dpcm else "PCM"
            ui_title = f"{mapper_name} {cap_str} {type_str} 音频播放器"

            self.log_message("[*] 正在通过 font.otf 动态渲染全局中文 UI 与字模...")
            self.generate_ui_assets(ui_title, self.song_name_var.get(), self.artist_var.get(), str_duration, str_info)

            is_m342_dpcm = "M342" in rom_type and "DPCM" in rom_type
            is_m342_7bpcm = "M342" in rom_type and "7BPCM" in rom_type

            # ==================== 1. M342 DPCM (保持原样不动) ====================
            if is_m342_dpcm:
                self.log_message(f"[*] 正在执行 M342 1-bit DPCM 采样 (等级 {rate_val}) ...")
                lowpass = freq_hz // 2
                af = f"acompressor=ratio=4:attack=5:release=50,lowpass=f={lowpass}"
                temp_raw = os.path.join(self.src_dir, "temp_raw.pcm")

                cmd = [self.ffmpeg_path, "-y", "-i", audio_path]
                if channel_mode == "仅左声道":
                    af += ",pan=mono|c0=FL"
                elif channel_mode == "仅右声道":
                    af += ",pan=mono|c0=FR"
                else:
                    cmd.extend(["-ac", "1"])
                cmd.extend(["-af", af, "-f", "u8", "-ar", str(freq_hz), temp_raw])
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW, check=True)

                with open(temp_raw, "rb") as f: pcm_data = f.read()

                dpcm_data = bytearray()
                level = (pcm_data[0] >> 1) if pcm_data else 64
                for i in range(0, len(pcm_data), 8):
                    byte_val = 0
                    for bit in range(8):
                        target = (pcm_data[i + bit] >> 1) if i + bit < len(pcm_data) else level
                        if target > level:
                            byte_val |= (1 << bit)
                            if level <= 125: level += 2
                        else:
                            if level >= 2: level -= 2
                    dpcm_data.append(byte_val)

                total_dpcm_bytes = len(dpcm_data)
                chunk_size = 4081
                i = 0
                all_audio_banks = []
                while i < len(dpcm_data):
                    bank = bytearray()
                    for _ in range(2):
                        c = dpcm_data[i:i + chunk_size]
                        c += bytes([0x00] * (chunk_size - len(c)))
                        i += chunk_size
                        bank.extend(c)
                        bank.extend(bytes([0x00] * 15))
                    all_audio_banks.append(bank)

                target_superbanks = self.m342_dpcm_superbank_map[rom_type]
                max_audio_banks = (target_superbanks - 1) * 62

                actual_banks = len(all_audio_banks)
                if actual_banks > max_audio_banks:
                    self.log_message(f"⚠️ 容量保护: 音频体积超出 {rom_type} 物理上限，自动执行截断！", "error")
                    all_audio_banks = all_audio_banks[:max_audio_banks]
                    actual_banks = max_audio_banks
                    total_dpcm_bytes = max_audio_banks * 8162

                end_superbank = actual_banks // 62
                end_subbank = actual_banks % 62
                if end_subbank == 0:
                    end_superbank -= 1
                    end_subbank = 62

                remainder = len(all_audio_banks) % 62
                if remainder != 0:
                    pad_count = 62 - remainder
                    self.log_message(f"[*] 正在填充 {pad_count} 个 8KB 静音块以对齐 512KB Superbank 边界...")
                    silent_bank = (bytes([0x55] * 4081) + bytes([0x00] * 15)) * 2
                    for _ in range(pad_count):
                        all_audio_banks.append(bytearray(silent_bank))

                total_superbanks = len(all_audio_banks) // 62
                self.log_message(f"[*] 音频跨越了 {total_superbanks} 个 Superbank。")

                has_hour = 1 if (total_dpcm_bytes * 8) / freq_hz >= 3600 else 0
                with open(os.path.join(self.src_dir, "config.asm"), "w", encoding="utf-8") as f:
                    f.write(f"TOTAL_SUPERBANKS = ${total_superbanks:02X}\n")
                    f.write(f"HAS_HOUR = {has_hour}\n")
                    f.write(f"DPCM_RATE = ${rate_val:02X}\n")
                    f.write(f"END_SUPERBANK = ${end_superbank:02X}\n")
                    f.write(f"END_SUBBANK = ${end_subbank:02X}\n")

                with open(os.path.join(self.src_dir, "m342_dpcm_main.asm"), "r", encoding="utf-8") as f:
                    code_lines = f.read().split('\n')

                temp_main = os.path.join(self.src_dir, "temp_m342_dpcm_main.asm")
                with open(temp_main, "w", encoding="utf-8") as f:
                    f.write('\n'.join(code_lines))

                self.log_message("[*] 正在编译底层 ASM 引擎...")
                b_res = subprocess.run([self.asm6f_path, "m342_dpcm_init.asm", "boot.bin"], cwd=self.src_dir, creationflags=CREATE_NO_WINDOW)
                m_res = subprocess.run([self.asm6f_path, "temp_m342_dpcm_main.asm", "main.bin"], cwd=self.src_dir, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
                if b_res.returncode != 0 or m_res.returncode != 0:
                    raise Exception(f"ASM 编译失败！\n{m_res.stderr}\n{m_res.stdout}")

                def load_and_pad(path):
                    with open(path, "rb") as f: d = f.read()
                    if len(d) < 8192: d = b'\xFF' * (8192 - len(d)) + d
                    return d[-8192:]

                boot_bank = load_and_pad(os.path.join(self.src_dir, "boot.bin"))
                main_bank = load_and_pad(os.path.join(self.src_dir, "main.bin"))

                self.log_message(f"[*] 正在装配超级架构 ROM (总体积: {(total_superbanks+1)*0.5:.1f} MB)...")
                prg_rom = bytearray()
                for _ in range(64): prg_rom.extend(boot_bank)
                chunk_idx = 0
                for _ in range(total_superbanks):
                    for i in range(64):
                        if i < 62:
                            prg_rom.extend(all_audio_banks[chunk_idx])
                            chunk_idx += 1
                        else:
                            prg_rom.extend(main_bank)

                prg_chunks = len(prg_rom) // 16384
                header = bytearray([0x4E, 0x45, 0x53, 0x1A, prg_chunks & 0xFF, 0x00, 0x60, 0x58, 0x01, (prg_chunks >> 8) & 0x0F, 0x00, 0x07, 0x00, 0x00, 0x00, 0x00])
                base_name = os.path.splitext(os.path.basename(audio_path))[0]
                final_out = os.path.join(self.base_dir, f"{base_name}_M342_{rom_type.split('_')[-1]}.nes")
                with open(final_out, "wb") as f:
                    f.write(header)
                    f.write(prg_rom)

                self.log_message(f"✅ 生成成功！文件：{os.path.basename(final_out)}", "success")
                self.root.after(0, lambda: messagebox.showinfo("完成", f"M342 DPCM 多页跨越 ROM 已生成！\n\n已保存为：{os.path.basename(final_out)}"))
                return

            # ==================== 2. M342 7-bit PCM (0爆音零页流水线) ====================
            if is_m342_7bpcm:
                sample_rate = rate_val
                self.log_message(f"[*] 正在执行 M342 7-bit PCM 采样 ({sample_rate} Hz, 0爆音等时引擎) ...")
                temp_raw = os.path.join(self.src_dir, "temp_raw.pcm")
                self._run_pcm_ffmpeg(audio_path, sample_rate, channel_mode, temp_raw)

                with open(temp_raw, "rb") as f: data = f.read()
                pcm_7bit = bytearray([b >> 1 for b in data])

                remainder = len(pcm_7bit) % 16384
                if remainder != 0:
                    pcm_7bit.extend(b'\x40' * (16384 - remainder))

                actual_audio_banks = max(1, len(pcm_7bit) // 16384)
                max_allowed_banks = self.m342_bank_map[rom_type]
                if 8 + actual_audio_banks > max_allowed_banks:
                    self.log_message(f"⚠️ 容量保护: 原体积超出 {rom_type} 限制，执行物理截断！", "error")
                    actual_audio_banks = max_allowed_banks - 8
                    pcm_7bit = pcm_7bit[:actual_audio_banks * 16384]

                stop_bank = 8 + actual_audio_banks
                total_banks = max(16, stop_bank)
                if total_banks > 4095:
                    if total_banks <= 4096: total_banks = 4096
                    elif total_banks <= 6144: total_banks = 6144
                    else: total_banks = 8192

                self.log_message(f"[*] 最终精确容量：{total_banks*16/1024:.2f} MB (音频 {actual_audio_banks} Banks)")
                play_banks_l = stop_bank & 0xFF
                play_banks_h = (stop_bank >> 8) & 0xFF

                res_init = subprocess.run([self.asm6f_path, "m342_7bpcm_init.asm", "init_bank.bin"], cwd=self.src_dir, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
                if res_init.returncode != 0: raise Exception(f"m342 init 汇编报错:\n{res_init.stderr}\n{res_init.stdout}")
                with open(os.path.join(self.src_dir, "init_bank.bin"), "rb") as f: init_bin_data = f.read().ljust(16384, b'\x00')[-16384:]

                with open(os.path.join(self.src_dir, "m342_7bpcm_main.asm"), "r", encoding="utf-8") as f: asm_code = f.read()
                asm_code = asm_code.replace("{PLAY_BANKS_L}", f"${play_banks_l:02X}")
                asm_code = asm_code.replace("{PLAY_BANKS_H}", f"${play_banks_h:02X}")
                asm_code = asm_code.replace("{SINGLE_PCM_ENGINES}", build_single_pcm_engines("m342", sample_rate, "$4011", "m342"))

                temp_main = os.path.join(self.src_dir, "temp_m342_7bpcm_main.asm")
                with open(temp_main, "w", encoding="utf-8") as f: f.write(asm_code)

                res_main = subprocess.run([self.asm6f_path, "temp_m342_7bpcm_main.asm", "main_bank.bin"], cwd=self.src_dir, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
                if res_main.returncode != 0: raise Exception(f"m342 main 汇编报错:\n{res_main.stderr}\n{res_main.stdout}")
                with open(os.path.join(self.src_dir, "main_bank.bin"), "rb") as f: main_bin_data = f.read().ljust(16384, b'\x00')[-16384:]

                prg_lsb, prg_msb = self.get_prg_header_bytes(total_banks)
                header = bytearray([0x4E, 0x45, 0x53, 0x1A, prg_lsb, 0x00, 0x60, 0x58, 0x01, prg_msb, 0x00, 0x07, 0x00, 0x00, 0x00, 0x00])
                final_rom = bytearray(header)
                final_rom.extend(main_bin_data)
                final_rom.extend(b'\x00' * (6 * 16384))
                final_rom.extend(init_bin_data)
                final_rom.extend(pcm_7bit)
                pad_size = (total_banks - 8 - actual_audio_banks) * 16384
                if pad_size > 0:
                    final_rom.extend(b'\x40' * pad_size)

                base_name = os.path.splitext(os.path.basename(audio_path))[0]
                final_out = os.path.join(self.base_dir, f"{base_name}_M342_{rom_type.split('_')[-1]}.nes")
                with open(final_out, "wb") as f: f.write(final_rom)

                self.log_message(f"✅ 生成完毕！文件已保存至: {os.path.basename(final_out)}", "success")
                self.root.after(0, lambda: messagebox.showinfo("成功", f"NES ROM 完美编译生成！\n\n已保存为：{os.path.basename(final_out)}"))
                return

            # ==================== 3. 其余 Mapper (M268 / MMC3 / M159 / M551 / MMC5) ====================
            is_m268 = "M268" in rom_type
            is_m159 = "M159" in rom_type
            is_m551 = "M551" in rom_type
            is_m682 = "M682" in rom_type
            actual_banks = 1

            end_is_chr = 0
            end_bank_l = 0
            end_bank_h = 0
            chr_stop_l = 2
            chr_stop_h = 0
            end_outer = 0
            end_inner = 1
            prg_lsb = "00"
            prg_msb = "00"
            chr_lsb = "01"
            rom_msb = "00"
            end_bank = 0
            chr_end_bank = 1

            if is_m268 and not is_dpcm:
                sample_rate = rate_val
                self.log_message(f"[*] 正在执行 M268 7-bit PCM 采样 ({sample_rate} Hz, 0爆音等时引擎) ...")
                temp_raw = os.path.join(self.src_dir, "temp_raw.pcm")
                self._run_pcm_ffmpeg(audio_path, sample_rate, channel_mode, temp_raw)

                with open(temp_raw, "rb") as f: data = f.read()
                processed = bytes([b >> 1 for b in data])
                actual_length = len(processed) if len(processed) > 0 else 256

                max_target_bytes = self.m268_size_map[rom_type]
                max_audio_banks = self.calculate_max_audio_banks(max_target_bytes)

                real_audio_banks = max(1, math.ceil(actual_length / 8192))
                if real_audio_banks > max_audio_banks:
                    self.log_message(f"⚠️ 容量保护: PCM 音频体积超出 {rom_type} 物理上限，自动执行截断！", "error")
                    real_audio_banks = max_audio_banks

                # 精确播放终点 (不把512KB对齐填充静音计入播放)
                end_outer = real_audio_banks // 63
                end_inner = real_audio_banks % 63

                rom_audio_banks = max(63, real_audio_banks)
                target_audio_size = rom_audio_banks * 8192
                if actual_length > real_audio_banks * 8192:
                    processed = processed[:real_audio_banks * 8192]
                if len(processed) < target_audio_size:
                    processed += b'\x40' * (target_audio_size - len(processed))

                total_blocks = math.ceil(rom_audio_banks / 63)
                target_bytes = total_blocks * 512 * 1024
                self.log_message(f"[*] M268 实际体积 {target_bytes/1024/1024:.2f} MB (真实音频 {real_audio_banks} Banks)")
                asm_tpl = "m268_7bpcm.asm"

            elif is_dpcm:
                # ==================== DPCM 保持原样不动 ====================
                self.log_message(f"[*] 正在执行 1-bit DPCM 采样 (等级 {rate_val}) ...")
                lowpass_freq = freq_hz // 2
                temp_raw = os.path.join(self.src_dir, "temp_raw.pcm")

                af_filter = f"acompressor=ratio=4:attack=5:release=50,lowpass=f={lowpass_freq}"
                cmd = [self.ffmpeg_path, "-y", "-i", audio_path]
                if channel_mode == "仅左声道":
                    af_filter += ",pan=mono|c0=FL"
                elif channel_mode == "仅右声道":
                    af_filter += ",pan=mono|c0=FR"
                else:
                    cmd.extend(["-ac", "1"])
                cmd.extend(["-af", af_filter, "-f", "u8", "-ar", str(freq_hz), temp_raw])
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW, check=True)

                with open(temp_raw, "rb") as f: pcm_data = f.read()

                self.log_message("[*] 正在编码 DPCM 数据流并重构区块结构 ...")
                dpcm_data = bytearray()
                level = (pcm_data[0] >> 1) if len(pcm_data) > 0 else 64
                for i in range(0, len(pcm_data), 8):
                    byte_val = 0
                    for bit in range(8):
                        target = (pcm_data[i + bit] >> 1) if i + bit < len(pcm_data) else level
                        if target > level:
                            byte_val |= (1 << bit)
                            if level <= 125: level += 2
                        else:
                            if level >= 2: level -= 2
                    dpcm_data.append(byte_val)

                formatted_data = bytearray()
                chunk_size = 4081
                idx = 0

                if is_m268:
                    max_target_bytes = self.m268_size_map[rom_type]
                    max_audio_banks = self.calculate_max_audio_banks(max_target_bytes)
                    actual_banks = max(1, (len(dpcm_data) + 8161) // 8162)
                    if actual_banks > max_audio_banks:
                        self.log_message(f"⚠️ 容量保护: DPCM 音频体积超出 {rom_type} 物理上限，自动执行截断！", "error")
                        actual_banks = max_audio_banks

                    actual_blocks = max(1, math.ceil(actual_banks / 63))
                    target_bytes = actual_blocks * 512 * 1024
                    self.log_message(f"[*] 动态压缩生效: M268 DPCM 实际生成体积将动态压缩至 {target_bytes/1024/1024:.1f} MB ({actual_blocks} Blocks)")

                    while idx < len(dpcm_data) and len(formatted_data) < actual_banks * 8192:
                        bank = bytearray()
                        for _ in range(2):
                            c = dpcm_data[idx:idx + chunk_size]
                            c += bytes([0x00] * (chunk_size - len(c)))
                            idx += chunk_size
                            bank.extend(c)
                            bank.extend(bytes([0x00] * 15))
                        formatted_data.extend(bank)

                    target_audio_size = actual_blocks * 63 * 8192
                    if len(formatted_data) < target_audio_size:
                        formatted_data.extend(bytes([0x00] * (target_audio_size - len(formatted_data))))
                    elif len(formatted_data) > target_audio_size:
                        formatted_data = formatted_data[:target_audio_size]

                    processed = formatted_data
                    asm_tpl = "m268_dpcm.asm"
                    end_bank_l = actual_banks & 0xFF
                    end_bank_h = (actual_banks >> 8) & 0xFF
                    total_blocks = actual_blocks

                elif "MMC3" in rom_type:
                    if "512KB" in rom_type:
                        max_banks, asm_tpl = 63, "mmc3_dpcm_512KB.asm"
                    elif "1MB" in rom_type:
                        max_banks, asm_tpl = 127, "mmc3_dpcm_1MB.asm"
                    else:
                        max_banks, asm_tpl = 255, "mmc3_dpcm_2MB.asm"

                    actual_banks = max(1, (len(dpcm_data) + 8161) // 8162)
                    if actual_banks > max_banks:
                        self.log_message(f"⚠️ 容量保护: DPCM 音频体积超出 {rom_type} 物理上限，自动执行截断！", "error")
                        actual_banks = max_banks

                    while idx < len(dpcm_data) and len(formatted_data) < max_banks * 8192:
                        bank = bytearray()
                        for _ in range(2):
                            c = dpcm_data[idx:idx + chunk_size]
                            c += bytes([0x00] * (chunk_size - len(c)))
                            idx += chunk_size
                            bank.extend(c)
                            bank.extend(bytes([0x00] * 15))
                        formatted_data.extend(bank)

                    target_size = max_banks * 8192
                    if len(formatted_data) < target_size:
                        formatted_data.extend(bytes([0x00] * (target_size - len(formatted_data))))
                    elif len(formatted_data) > target_size:
                        formatted_data = formatted_data[:target_size]
                else:
                    actual_banks = max(1, (len(dpcm_data) + 8161) // 8162)
                    if actual_banks > 127:
                        self.log_message(f"⚠️ 容量保护: DPCM 音频体积超出 {rom_type} 物理上限，自动执行截断！", "error")
                        actual_banks = 127

                    while idx < len(dpcm_data) and len(formatted_data) < 127 * 8192:
                        bank = bytearray()
                        for _ in range(2):
                            c = dpcm_data[idx:idx + chunk_size]
                            c += bytes([0x00] * (chunk_size - len(c)))
                            idx += chunk_size
                            bank.extend(c)
                            bank.extend(bytes([0x00] * 15))
                        formatted_data.extend(bank)

                    target_size = 127 * 8192
                    if len(formatted_data) < target_size:
                        formatted_data.extend(bytes([0x00] * (target_size - len(formatted_data))))
                    elif len(formatted_data) > target_size:
                        formatted_data = formatted_data[:target_size]
                    asm_tpl = "mmc5_dpcm_1MB.asm"

                if not is_m268:
                    with open(os.path.join(self.src_dir, "temp_prg_audio.bin"), "wb") as f:
                        f.write(formatted_data)

            else:
                sample_rate = rate_val
                bit_label = "8-bit" if is_8bpcm else "7-bit"
                self.log_message(f"[*] 正在执行 {bit_label} PCM 采样 ({sample_rate} Hz, 0爆音等时引擎) ...")
                temp_raw = os.path.join(self.src_dir, "temp_raw.pcm")
                self._run_pcm_ffmpeg(audio_path, sample_rate, channel_mode, temp_raw)

                with open(temp_raw, "rb") as f: data = f.read()
                if is_8bpcm:
                    processed = data
                    pad_byte = b'\x80'
                else:
                    processed = bytes([b >> 1 for b in data])
                    pad_byte = b'\x40'

                actual_length = len(processed) if len(processed) > 0 else 256
                total_pages = max(1, math.ceil(actual_length / 256))
                prg_max_pages = 1016 * 4  # 127 * 32 pages

                if total_pages <= prg_max_pages:
                    end_is_chr = 0
                    end_bank_l = (total_pages - 1) // 32
                    end_bank_h = 0
                else:
                    end_is_chr = 1
                    chr_pages = total_pages - prg_max_pages
                    max_chr_banks = 508 if "3MB" in rom_type else 254
                    chr_banks_used = min(max_chr_banks, math.ceil(chr_pages / 16))
                    chr_stop_bank = 2 + chr_banks_used
                    chr_stop_l = chr_stop_bank & 0xFF
                    chr_stop_h = (chr_stop_bank >> 8) & 0xFF

                if is_m682:
                    prg_sz = 478 * 16384
                    chr_sz = 959 * 8192
                    asm_tpl = "m682_7bpcm_15MB.asm"
                    if actual_length > prg_sz + chr_sz:
                        self.log_message(f"⚠️ 容量保护: PCM 音频体积超出 {rom_type} 物理上限，自动执行截断！", "error")
                    if actual_length <= prg_sz:
                        m682_has_chr = False
                        prg_stop_bank = 2 + max(1, math.ceil(actual_length / 16384))
                        m682_prg_stop_l = prg_stop_bank & 0xFF
                        m682_prg_stop_h = (prg_stop_bank >> 8) & 0xFF
                        m682_chr_stop_l, m682_chr_stop_h = 1, 0
                    else:
                        m682_has_chr = True
                        m682_prg_stop_l, m682_prg_stop_h = 0xE0, 0x01
                        chr_bytes = min(chr_sz, actual_length - prg_sz)
                        chr_stop_bank = 1 + max(1, math.ceil(chr_bytes / 8192))
                        m682_chr_stop_l = chr_stop_bank & 0xFF
                        m682_chr_stop_h = (chr_stop_bank >> 8) & 0xFF

                    processed = processed[:prg_sz + chr_sz].ljust(prg_sz + chr_sz, pad_byte)
                    with open(os.path.join(self.src_dir, "temp_prg_audio.bin"), "wb") as f:
                        f.write(processed[:prg_sz])
                    with open(os.path.join(self.src_dir, "temp_chr_audio.bin"), "wb") as f:
                        f.write(processed[prg_sz:])

                elif is_m159:
                    target_size = 4080 * 1024
                    asm_tpl = "m159_7bpcm_4MB.asm"
                    actual_banks = max(1, min(255, math.ceil(actual_length / 16384)))
                    if actual_length > target_size:
                        self.log_message(f"⚠️ 容量保护: PCM 音频体积超出 {rom_type} 物理上限，自动执行截断！", "error")
                        processed = processed[:target_size]
                    elif actual_length < target_size:
                        processed += pad_byte * (target_size - actual_length)
                    with open(os.path.join(self.src_dir, "temp_prg_audio.bin"), "wb") as f:
                        f.write(processed)

                elif "MMC3_7BPCM" in rom_type:
                    if "512KB" in rom_type:
                        target_size, asm_tpl, max_actual_banks = 504 * 1024, "mmc3_7bpcm_512KB.asm", 63
                    elif "1MB" in rom_type:
                        target_size, asm_tpl, max_actual_banks = 1016 * 1024, "mmc3_7bpcm_1MB.asm", 127
                    else:
                        target_size, asm_tpl, max_actual_banks = 2040 * 1024, "mmc3_7bpcm_2MB.asm", 255

                    actual_banks = max(1, min(max_actual_banks, math.ceil(actual_length / 8192)))
                    if actual_length > target_size:
                        self.log_message(f"⚠️ 容量保护: PCM 音频体积超出 {rom_type} 物理上限，自动执行截断！", "error")
                        processed = processed[:target_size]
                    elif actual_length < target_size:
                        processed += pad_byte * (target_size - actual_length)
                    with open(os.path.join(self.src_dir, "temp_prg_audio.bin"), "wb") as f:
                        f.write(processed)

                elif is_m551:
                    chunk_audio_size = 32512
                    boot_stub = bytearray([
                        0x78, 0xD8, 0xA9, 0x00, 0x8D, 0x00, 0x48, 0x8D, 0x02, 0x48, 0x8D, 0x01, 0x48, 0x4C, 0x00, 0xC0,
                        0xEA, 0xEA, 0xEA, 0xEA, 0xEA, 0xEA, 0xEA, 0xEA, 0xEA, 0xEA,
                        0xE0, 0xFF, 0xE0, 0xFF, 0xE0, 0xFF
                    ])

                    if "6MB" in rom_type:
                        asm_tpl = "m551_7bpcm_6MB.asm"
                        max_m551_banks = 127
                        max_prg_bytes = max_m551_banks * chunk_audio_size
                        max_chr_banks = 255
                        chr_chunk_size = 8192
                        max_total_bytes = max_prg_bytes + max_chr_banks * chr_chunk_size

                        if actual_length > max_total_bytes:
                            self.log_message(f"⚠️ 容量保护: PCM 音频体积超出 {rom_type} 物理上限，自动执行截断！", "error")

                        if actual_length > max_prg_bytes:
                            prg_processed = processed[:max_prg_bytes]
                            chr_processed = processed[max_prg_bytes:]
                        else:
                            prg_processed = processed
                            chr_processed = b""

                        actual_banks = max(1, math.ceil(len(prg_processed) / chunk_audio_size))
                        total_16k_banks = (1 + actual_banks) * 2
                        prg_lsb = f"{total_16k_banks & 0xFF:02X}"

                        target_audio_len = actual_banks * chunk_audio_size
                        prg_processed = bytearray(prg_processed)
                        if len(prg_processed) < target_audio_len:
                            prg_processed += pad_byte * (target_audio_len - len(prg_processed))

                        final_prg = bytearray()
                        for b in range(actual_banks):
                            chunk = prg_processed[b * chunk_audio_size:(b + 1) * chunk_audio_size]
                            full_chunk = bytearray(32768)
                            full_chunk[0:len(chunk)] = chunk
                            for i in range(len(chunk), 32736): full_chunk[i] = pad_byte[0]
                            full_chunk[32736:] = boot_stub
                            final_prg.extend(full_chunk)

                        with open(os.path.join(self.src_dir, "temp_prg_audio.bin"), "wb") as f:
                            f.write(final_prg)
                        end_bank = actual_banks + 1

                        if len(chr_processed) > max_chr_banks * chr_chunk_size:
                            chr_processed = chr_processed[:max_chr_banks * chr_chunk_size]
                        actual_chr_banks = math.ceil(len(chr_processed) / chr_chunk_size)
                        chr_processed = bytearray(chr_processed)
                        if len(chr_processed) < actual_chr_banks * chr_chunk_size:
                            chr_processed += pad_byte * (actual_chr_banks * chr_chunk_size - len(chr_processed))

                        with open(os.path.join(self.src_dir, "temp_chr_audio.bin"), "wb") as f:
                            f.write(chr_processed)

                        chr_end_bank = actual_chr_banks + 1
                        chr_lsb = f"{chr_end_bank & 0xFF:02X}"
                        rom_msb_val = ((total_16k_banks >> 8) & 0x0F) | (((chr_end_bank >> 8) & 0x0F) << 4)
                        rom_msb = f"{rom_msb_val:02X}"
                    else:
                        asm_tpl = "m551_7bpcm_4MB.asm"
                        max_m551_banks = 127
                        actual_banks = max(1, math.ceil(actual_length / chunk_audio_size))
                        if actual_banks > max_m551_banks:
                            self.log_message(f"⚠️ 容量保护: PCM 音频体积超出 {rom_type} 物理上限，自动执行截断！", "error")
                            actual_banks = max_m551_banks

                        total_16k_banks = (1 + actual_banks) * 2
                        prg_lsb = f"{total_16k_banks & 0xFF:02X}"
                        prg_msb = f"{(total_16k_banks >> 8) & 0x0F:02X}"

                        target_audio_len = actual_banks * chunk_audio_size
                        processed = bytearray(processed[:target_audio_len])
                        if len(processed) < target_audio_len:
                            processed += pad_byte * (target_audio_len - len(processed))

                        final_prg = bytearray()
                        for b in range(actual_banks):
                            chunk = processed[b * chunk_audio_size:(b + 1) * chunk_audio_size]
                            full_chunk = bytearray(32768)
                            full_chunk[0:len(chunk)] = chunk
                            for i in range(len(chunk), 32736): full_chunk[i] = pad_byte[0]
                            full_chunk[32736:] = boot_stub
                            final_prg.extend(full_chunk)

                        with open(os.path.join(self.src_dir, "temp_prg_audio.bin"), "wb") as f:
                            f.write(final_prg)
                        end_bank = actual_banks + 1
                else:
                    if "3MB" in rom_type:
                        prg_sz, chr_sz = 1016 * 1024, 2032 * 1024
                        asm_tpl = "mmc5_8bpcm_3MB.asm" if is_8bpcm else "mmc5_7bpcm_3MB.asm"
                    else:
                        prg_sz, chr_sz = 1016 * 1024, 1016 * 1024
                        asm_tpl = "mmc5_8bpcm_2MB.asm" if is_8bpcm else "mmc5_7bpcm_2MB.asm"

                    if len(processed) > prg_sz + chr_sz:
                        self.log_message(f"⚠️ 容量保护: PCM 音频体积超出 {rom_type} 物理上限，自动执行截断！", "error")

                    processed = processed[:prg_sz + chr_sz].ljust(prg_sz + chr_sz, pad_byte)
                    with open(os.path.join(self.src_dir, "temp_prg_audio.bin"), "wb") as f:
                        f.write(processed[:prg_sz])
                    with open(os.path.join(self.src_dir, "temp_chr_audio.bin"), "wb") as f:
                        f.write(processed[prg_sz:])

            # ==================== 4. 注入汇编模板参数 ====================
            self.log_message("[*] 正在注入汇编硬件代码配置...")
            with open(os.path.join(self.src_dir, asm_tpl), "r", encoding="utf-8") as f:
                code_text = f.read()

            if is_m268 and is_dpcm:
                code_text = code_text.replace('{TOTAL_BLOCKS}', f'${total_blocks:02X}')
                code_text = code_text.replace('{END_BANK_L}', f'${end_bank_l:02X}')
                code_text = code_text.replace('{END_BANK_H}', f'${end_bank_h:02X}')
                code_text = code_text.replace('{DPCM_RATE}', f'${rate_val:02X}')
            elif is_m268 and not is_dpcm:
                code_text = code_text.replace('{END_OUTER}', f'${end_outer:02X}')
                code_text = code_text.replace('{END_INNER}', f'${end_inner:02X}')
                code_text = code_text.replace('{SINGLE_PCM_ENGINES}', build_single_pcm_engines("m268", rate_val, "$4011", "m268"))
            elif is_dpcm:
                code_text = re.sub(r'DPCM_RATE\s*=\s*\$[0-9A-Fa-f]+', f'DPCM_RATE = ${rate_val:02X}', code_text)
                code_text = re.sub(r'TOTAL_BANKS\s*=\s*\$[0-9A-Fa-f]+', f'TOTAL_BANKS = ${actual_banks:02X}', code_text)
            elif is_m682:
                code_text = code_text.replace('{PRG_STOP_L}', f'${m682_prg_stop_l:02X}')
                code_text = code_text.replace('{PRG_STOP_H}', f'${m682_prg_stop_h:02X}')
                code_text = code_text.replace('{CHR_STOP_L}', f'${m682_chr_stop_l:02X}')
                code_text = code_text.replace('{CHR_STOP_H}', f'${m682_chr_stop_h:02X}')
                code_text = code_text.replace('{SINGLE_PCM_DUAL_ENGINES}', build_dual_pcm_engines("m682_dual", rate_val, "$4011", "m682d", has_chr=m682_has_chr))
            elif is_m159:
                code_text = code_text.replace('{END_BANK}', f'${actual_banks:02X}')
                code_text = code_text.replace('{SINGLE_PCM_ENGINES}', build_single_pcm_engines("m159", rate_val, "$4011", "m159"))
            elif "MMC3_7BPCM" in rom_type:
                code_text = code_text.replace('{END_BANK}', f'${actual_banks:02X}')
                code_text = code_text.replace('{SINGLE_PCM_ENGINES}', build_single_pcm_engines("mmc3", rate_val, "$4011", "mmc3"))
            elif is_m551:
                code_text = code_text.replace('{END_BANK}', f'${end_bank:02X}')
                code_text = code_text.replace('{PRG_LSB}', prg_lsb)
                if "6MB" in rom_type:
                    code_text = code_text.replace('{CHR_END_BANK}', f'${chr_end_bank:02X}')
                    code_text = code_text.replace('{CHR_LSB}', chr_lsb)
                    code_text = code_text.replace('{ROM_MSB}', rom_msb)
                    code_text = code_text.replace('{SINGLE_PCM_DUAL_ENGINES}', build_dual_pcm_engines("m551_dual", rate_val, "$4011", "m551d", has_chr=(chr_end_bank > 1)))
                else:
                    code_text = code_text.replace('{PRG_MSB}', prg_msb)
                    code_text = code_text.replace('{SINGLE_PCM_PRG_ENGINES}', build_single_pcm_engines("m551_prg", rate_val, "$4011", "m551p"))
            else:
                # MMC5 7BPCM ($4011 原生7位无直流爆音) / 8BPCM ($5011 MMC5扩展8位)
                mmc5_dac = "$5011" if is_8bpcm else "$4011"
                code_text = code_text.replace('{END_IS_CHR}', str(end_is_chr))
                code_text = code_text.replace('{END_BANK_L}', f'${end_bank_l:02X}')
                code_text = code_text.replace('{CHR_STOP_L}', f'${chr_stop_l:02X}')
                code_text = code_text.replace('{CHR_STOP_H}', f'${chr_stop_h:02X}')
                code_text = code_text.replace('{SINGLE_PCM_DUAL_ENGINES}', build_dual_pcm_engines("mmc5_dual", rate_val, mmc5_dac, "m5d", has_chr=(end_is_chr == 1)))

            temp_asm = os.path.join(self.src_dir, "temp_main.asm")
            with open(temp_asm, "w", encoding="utf-8") as f:
                f.write(code_text)

            self.log_message("[*] 调用 asm6f 编译内核引擎...")
            base_name = os.path.splitext(os.path.basename(audio_path))[0]
            rom_label = rom_type.split('_')[-1]
            mapper_prefix = rom_type.split('_')[0]
            final_out = os.path.join(self.base_dir, f"{base_name}_{mapper_prefix}_{rom_label}.nes")

            if is_m268:
                temp_font_path = os.path.join(self.src_dir, "temp_font.chr")
                if os.path.exists(temp_font_path):
                    with open(temp_font_path, "rb") as f: font_data = f.read()
                    with open(temp_font_path, "wb") as f: f.write(font_data[:4096])

                res = subprocess.run([self.asm6f_path, "temp_main.asm", "system_bank.bin"], cwd=self.src_dir, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
                if res.returncode != 0: raise Exception(f"ASM 编译失败！\n{res.stderr}\n{res.stdout}")

                with open(os.path.join(self.src_dir, "system_bank.bin"), "rb") as f:
                    sys_bank = f.read()
                if len(sys_bank) < 8192: sys_bank = sys_bank.ljust(8192, b'\x00')
                elif len(sys_bank) > 8192: sys_bank = sys_bank[-8192:]

                prg_chunks = target_bytes // 16384
                prg_lsb = prg_chunks & 0xFF
                prg_msb = (prg_chunks >> 8) & 0x0F
                header = bytearray([0x4E, 0x45, 0x53, 0x1A, prg_lsb, 0x00, 0xC0, 0x08, 0x01, prg_msb, 0x00, 0x07, 0x00, 0x00, 0x00, 0x00])
                final_rom = bytearray(header)

                total_8k_banks = target_bytes // 8192
                blocks = math.ceil(total_8k_banks / 64)
                audio_idx = 0
                for block_idx in range(blocks):
                    banks_in_this_block = min(64, total_8k_banks - block_idx * 64)
                    audio_banks_in_this_block = max(0, banks_in_this_block - 1)
                    chunk_size = audio_banks_in_this_block * 8192
                    chunk = processed[audio_idx:audio_idx + chunk_size]
                    if len(chunk) < chunk_size: chunk += b'\x40' * (chunk_size - len(chunk))
                    final_rom.extend(chunk)
                    if banks_in_this_block > 0: final_rom.extend(sys_bank)
                    audio_idx += chunk_size

                with open(final_out, "wb") as f: f.write(final_rom)
            else:
                res = subprocess.run([self.asm6f_path, "temp_main.asm", "output_temp.nes"], cwd=self.src_dir, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
                if res.returncode != 0: raise Exception(f"ASM 编译失败！\n{res.stderr}\n{res.stdout}")
                shutil.move(os.path.join(self.src_dir, "output_temp.nes"), final_out)

            self.log_message(f"✅ 生成完毕！文件已保存至: {os.path.basename(final_out)}", "success")
            self.root.after(0, lambda: messagebox.showinfo("成功", f"NES ROM 完美编译生成！\n\n已保存为：{os.path.basename(final_out)}"))

        except Exception as e:
            error_msg = str(e)
            self.log_message(f"❌ 编译失败:\n{error_msg}", "error")
            self.root.after(0, lambda msg=error_msg: messagebox.showerror("汇编代码错误", msg))
        finally:
            if self.auto_clean_var.get():
                for f_name in ["temp_raw.pcm", "temp_prg_audio.bin", "temp_chr_audio.bin", "temp_screen.bin", "temp_main.asm", "output_temp.nes", "system_bank.bin", "temp_font.chr", "temp_m342_7bpcm_main.asm", "temp_m342_dpcm_main.asm", "init_bank.bin", "main_bank.bin", "config.asm", "duration.asm", "boot.bin", "main.bin"]:
                    p = os.path.join(self.src_dir, f_name)
                    if os.path.exists(p): os.remove(p)
            self.root.after(0, lambda: self.compile_btn.config(state="normal", text="一键转换并生成 NES"))


if __name__ == "__main__":
    root = tk.Tk()
    app = NESCompilerGUI(root)
    root.mainloop()