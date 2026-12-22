; ==============================================================================
; m342_7bpcm_multi_main.asm - Mapper 342 全功能无爆音专辑播放器
; 支持：全码率0抖动切Bank + 双沿防花屏动态时长(00:00/00:00) + 全码率<=65ms极速按键
;       + 低码率3页极速计时 + 曲尾精确停播 + 播放中SELECT零卡顿无缝切模式
;       + 暂停/停止 + 全模式连续5秒结转快进快退(单曲循环正反绕) + 上下连切
; ==============================================================================

PPU_CTRL   = $2000
PPU_MASK   = $2001
PPU_STATUS = $2002
PPU_SCROLL = $2005
PPU_ADDR   = $2006
PPU_DATA   = $2007

; --- 零页变量区 ($00-$4F，与 $50-$FF 音频热核完全隔离) ---
PTR_L           = $00
PTR_H           = $01
CURRENT_BANK_L  = $02
CURRENT_BANK_H  = $03
TARGET_BANK_L   = $04
TARGET_BANK_H   = $05
PAD_STATE       = $06
PAD_STATE_OLD   = $07

CURSOR_POS      = $08   ; 热复位保留
PLAY_MODE       = $09   ; 热复位保留 (0=顺序,1=循环,2=单曲,3=单曲循环,4=随机)
PLAYER_STATE    = $0A   ; 0=待机, 1=播放, 2=暂停
PLAYING_TRACK   = $0B
BUFFER_STATE    = $0C
PPU_CTRL_VAL    = $0D   ; 与 BUFFER_STATE 同步 ($00 或 $10)，供 $0400/$0150 恢复
EXIT_REASON     = $0E   ; 0=自然播完, 1=播放中按键退出
BOOT_MAGIC      = $0F   ; $A5，热复位保留

DDA_ACC         = $10
TEMP_OR         = $11
TMR_PENDING     = $11   ; 播放态复用，高码率两阶段计时挂起标志
SHUFFLE_IDX     = $12
RAND_SEED       = $13   ; 热复位混淆保留
TEMP_PAD        = $14
LAST_BANK_H     = $15   ; 末 Bank 高字节 (曲尾精确停播)
TARGET_END_PAGE = $16   ; 曲尾真实停止页 ($81-$B9)
SYS_REGION      = $17   ; 0=NTSC, 1=PAL, 2=Dendy (init.asm 探测)
HUB_LIMIT       = $18   ; task_hub 切入等待的页阈值 (开机 $18-$1B 检查后复用)
WAIT_TARGET     = $19   ; wait_b9 触发页 ($B9 或曲尾真实页)
STOP_FLAG       = $1A   ; 0=切下一Bank, 1=到达曲尾立刻停播
LAST_BANK_L     = $1B   ; 末 Bank 低字节 (曲尾精确停播)
TEMP_RAND       = $1C
NEXT_BANK_FN    = $1D
IS_WARM_BOOT    = $1E
FRAME_CNT       = $1F   ; 独立帧计数器

CUR_PAGE        = $20   ; 当前播放页 ($80-$BF)
CUR_OFF         = $21   ; 当前页内偏移 Y
LAST_DAC        = $22   ; 退出时的 $4011 采样值 (用于防爆音软静音斜坡)
; $23-$2A: 曲目编号 Tile 缓存
; $2B-$32: 总时长 Tile 缓存
; $33-$3A: 已播时长 Tile 缓存 (供 $0400 微步刷屏直接读取)
DIG_M1          = $3B
DIG_M2          = $3C
DIG_S1          = $3D
DIG_S2          = $3E
ELAPSED_SEC_L   = $3F
ELAPSED_SEC_H   = $40
NEXT_SEC_BNK_L  = $41
NEXT_SEC_PAGE   = $42
NEXT_SEC_TRIG   = $43
SEC_FRAC_ACC    = $44
NORM_BNE_VAL    = $45
POLL_BNE_VAL    = $46
PAD_RELEASED    = $47
VBL_STAGE       = $48   ; 双沿防花屏阶段标志 (0=丢弃首沿, 1=次沿开写)
NEXT_SEC_BNK_P1 = $49   ; NEXT_SEC_BNK_L + 1 (防漏秒补触发)
MODE_DIRTY      = $4A   ; 1 = 待在 VBlank 无缝刷新模式文字
SHUFFLE_DIRTY   = $4B   ; 1 = 随机模式延迟洗牌标志
TEMP_A          = $4C
TEMP_B          = $4D
TEMP_C          = $4E
TEMP_D          = $4F

; --- 非零页暂存变量 ($05F0-$05F8，位于 $0500 空闲尾部) ---
TEMP_E          = $05F0
SCRUB_REM       = $05F1
HOP_GUARD       = $05F2
WAS_PLAYING     = $05F3
HOLD_TIMER      = $05F4
TARGET_END_HUB  = $05F5 ; 末 Bank 的 HUB_LIMIT (4周期绝对寻址，与 bank_s2 对齐)
TARGET_END_FLG  = $05F6 ; 末 Bank 的 STOP_FLAG (4周期绝对寻址，与 bank_s3 对齐)
PPU_ADDR_DEST_H = $05F7
PPU_ADDR_DEST_L = $05F8

; --- 编译期注入常量 ---
PAL_SHIFT_1C          = {PAL_SHIFT_1C}
DEFAULT_HUB_LIMIT     = {DEFAULT_HUB_LIMIT}
FULL_BANK_WAIT_TARGET = {FULL_BANK_WAIT_TARGET}
END_HUB_MARGIN        = {END_HUB_MARGIN}
PAGES_PER_SEC_INT     = {PAGES_PER_SEC_INT}
PAGES_PER_SEC_FRAC  = {PAGES_PER_SEC_FRAC}
BANKS_PER_SEC       = {BANKS_PER_SEC}
PAGES_MOD64_PER_SEC = {PAGES_MOD64_PER_SEC}

; --- RAM 固定跳板入口 ---
pad_exit_now_entry  = $05D0

.base $8000

START:
    SEI
    CLD
    LDY SYS_REGION
    LDX #$40
    STX $4017

    LDA BOOT_MAGIC
    CMP #$A5
    BNE cold_boot

    LDA $18
    CMP #$A5
    BNE do_warm_boot
    LDA $19
    CMP #$5A
    BNE do_warm_boot
    LDA $1A
    CMP #$3C
    BNE do_warm_boot
    LDA $1B
    CMP #$C3
    BNE do_warm_boot

do_warm_boot:
    JMP warm_boot

cold_boot:
    LDX #$FF
    TXS
    INX
    STX PPU_CTRL
    STX PPU_MASK
    STX $4010
    STX $4015
    LDA #$40
    STA $4011

    LDA #$00
clear_zp:
    STA $00, X
    INX
    BNE clear_zp

    STY SYS_REGION
    STA IS_WARM_BOOT    ; 0 = 冷开机，显示操作说明页
    STA PLAY_MODE
    JMP common_init

warm_boot:
    LDX #$FF
    TXS
    INX
    STX PPU_CTRL
    STX PPU_MASK
    STX $4010
    STX $4015
    LDA #$40
    STA $4011

    LDA RAND_SEED       ; 保护随机种子，杜绝热复位假随机
    EOR FRAME_CNT
    PHA

    LDA #$00
    STA $00
    STA $01
    STA $02
    STA $03
    STA $04
    STA $05
    STA $06
    STA $07
    STA $0A
    STA $0B
    STA $0C
    STA $0D
    STA $0E

    LDX #$10
clear_zp_warm:
    STA $00, X
    INX
    BNE clear_zp_warm

    PLA
    STA RAND_SEED
    STY SYS_REGION

    LDA #$01
    STA IS_WARM_BOOT    ; 1 = 热复位，跳过说明页直进主界面
    JMP common_init

; ------------------------------------------------------------------
; 双屏重载与开机操作说明页
; ------------------------------------------------------------------
common_init:
    LDX #$00
copy_unlocker_warn:
    LDA unlocker_src, x
    STA $0400, x
    INX
    CPX #(unlocker_end - unlocker_src)
    BNE copy_unlocker_warn
    JSR $0400

    JSR safe_wait_vblank
    JSR safe_wait_vblank

    BIT PPU_STATUS
    LDA #$20
    STA PPU_ADDR
    LDA #$00
    STA PPU_ADDR
    LDX #$10
    LDY #$00
clear_vram_warn:
    STA PPU_DATA
    INY
    BNE clear_vram_warn
    DEX
    BNE clear_vram_warn

    ; --- 冷开机硬件制式闪屏反馈 ---
    LDA IS_WARM_BOOT
    BNE skip_color_flash

    JSR safe_wait_vblank
    LDA #$3F
    STA PPU_ADDR
    LDA #$00
    STA PPU_ADDR

    LDA SYS_REGION
    CMP #$01
    BEQ @color_pal
    CMP #$02
    BEQ @color_dendy
@color_ntsc:
    LDA #$14            ; NTSC: 粉红
    BNE @write_color
@color_pal:
    LDA #$1A            ; PAL: 绿色
    BNE @write_color
@color_dendy:
    LDA #$27            ; Dendy: 橙色
@write_color:
    STA PPU_DATA
    LDA #$00
    STA PPU_ADDR
    STA PPU_ADDR

    LDX #15
@delay_color:
    JSR safe_wait_vblank
    DEX
    BNE @delay_color
skip_color_flash:

    JSR safe_wait_vblank
    LDA #$3F
    STA PPU_ADDR
    LDA #$00
    STA PPU_ADDR
    LDX #$00
load_palette_shared:
    LDA palette_data, x
    STA PPU_DATA
    INX
    CPX #$20
    BNE load_palette_shared

    LDA IS_WARM_BOOT
    BNE skip_warning_screen

    ; --- 加载开机操作说明页字库与画面 ---
    JSR safe_wait_vblank
    LDA #$00
    STA PPU_ADDR
    STA PPU_ADDR
    LDA #<boot_font_data
    STA PTR_L
    LDA #>boot_font_data
    STA PTR_H
    LDX #$0E
    LDY #$00
@copy_boot_font:
    LDA (PTR_L), Y
    STA PPU_DATA
    INY
    BNE @copy_boot_font
    INC PTR_H
    DEX
    BNE @copy_boot_font

    JSR safe_wait_vblank
    LDA #$20
    STA PPU_ADDR
    LDA #$00
    STA PPU_ADDR
    LDA #<boot_nametable_data
    STA PTR_L
    LDA #>boot_nametable_data
    STA PTR_H
    LDX #$04
    LDY #$00
@copy_boot_nt:
    LDA (PTR_L), Y
    STA PPU_DATA
    INY
    BNE @copy_boot_nt
    INC PTR_H
    DEX
    BNE @copy_boot_nt

    JSR safe_wait_vblank
    LDA #$00
    STA PPU_CTRL
    STA PPU_SCROLL
    STA PPU_SCROLL
    LDA #%00001010
    STA PPU_MASK

@wait_for_user:
    JSR safe_wait_vblank
    JSR read_pad
    LDA PAD_STATE
    BEQ @wait_for_user

@wait_release_boot:
    JSR safe_wait_vblank
    JSR read_pad
    LDA PAD_STATE
    BNE @wait_release_boot

    JSR safe_wait_vblank
    LDA #$00
    STA PPU_MASK

skip_warning_screen:
    JSR safe_wait_vblank
    LDA #$00
    STA PPU_ADDR
    STA PPU_ADDR
    JSR copy_main_font

    JSR safe_wait_vblank
    LDA #$10
    STA PPU_ADDR
    LDA #$00
    STA PPU_ADDR
    JSR copy_main_font

    JSR safe_wait_vblank
    LDA #$20
    STA PPU_ADDR
    LDA #$00
    STA PPU_ADDR
    LDA #<main_nametable_data
    STA PTR_L
    LDA #>main_nametable_data
    STA PTR_H
    LDX #$04
    LDY #$00
@copy_main_nt:
    LDA (PTR_L), Y
    STA PPU_DATA
    INY
    BNE @copy_main_nt
    INC PTR_H
    DEX
    BNE @copy_main_nt

    LDA #$A5
    STA BOOT_MAGIC

full_init:
    LDA #$00
    STA PPU_MASK

    LDX #$00
clear_ram:
    LDA #$00
    STA $0100, x
    STA $0200, x
    STA $0300, x
    STA $0400, x
    STA $0500, x
    STA $0600, x
    STA $0700, x
    INX
    BNE clear_ram

    ; --- 热复位随机序列重建 ---
    LDA PLAY_MODE
    CMP #$04
    BNE skip_random_recovery
    JSR generate_shuffle_list
    LDX #$00
@find_anchor:
    LDA $0600, X
    CMP CURSOR_POS
    BEQ @found_anchor
    INX
    CPX #{TRACK_COUNT}
    BNE @find_anchor
@found_anchor:
    STX SHUFFLE_IDX
skip_random_recovery:

    ; --- 注入按制式定制的 4 块热区 ($0050, $0400, $0150, $0200) ---
    LDA SYS_REGION
    CMP #$01
    BEQ @load_pal
    CMP #$02
    BEQ @load_dendy
@load_ntsc:
    LDA #<zp_routine_ntsc_rom
    STA PTR_L
    LDA #>zp_routine_ntsc_rom
    STA PTR_H
    JMP @do_copy_region
@load_pal:
    LDA #<zp_routine_pal_rom
    STA PTR_L
    LDA #>zp_routine_pal_rom
    STA PTR_H
    JMP @do_copy_region
@load_dendy:
    LDA #<zp_routine_dendy_rom
    STA PTR_L
    LDA #>zp_routine_dendy_rom
    STA PTR_H

@do_copy_region:
    LDY #$00
@cp_zp:
    LDA (PTR_L), Y
    STA $0050, Y
    INY
    CPY #$B0
    BNE @cp_zp

    CLC
    LDA PTR_L
    ADC #$B0
    STA PTR_L
    BCC @no_c1
    INC PTR_H
@no_c1:
    LDY #$00
@cp_p4:
    LDA (PTR_L), Y
    STA $0400, Y
    INY
    BNE @cp_p4
    INC PTR_H
@cp_p1_mode:
    LDA (PTR_L), Y
    STA $0150, Y
    INY
    CPY #$A8            ; 168 字节无缝刷模式字微程序 ($0150-$01F7)
    BNE @cp_p1_mode

    CLC
    LDA PTR_L
    ADC #$A8
    STA PTR_L
    BCC @no_c2
    INC PTR_H
@no_c2:
    LDY #$00
@cp_p2_pad:
    LDA (PTR_L), Y
    STA $0200, Y        ; 256 字节页内极速按键/SELECT 微步引擎 ($0200-$02FF)
    INY
    BNE @cp_p2_pad

    ; 拷贝 80 字节模式文字 Tile 表至栈底闲置区 ($0100-$014F)
    LDX #$00
@cp_mode_tbl:
    LDA mode_text_data, X
    STA $0100, X
    INX
    CPX #80
    BNE @cp_mode_tbl

    ; --- 注入共享流水线 ($0300, $0700, $0620) ---
    IF PAL_SHIFT_1C
    LDA SYS_REGION
    CMP #$01
    BNE @use_std_shared
    LDA #<p3_shared_s1_rom
    STA PTR_L
    LDA #>p3_shared_s1_rom
    STA PTR_H
    JMP @do_copy_shared
@use_std_shared:
    ENDIF
    LDA #<p3_shared_rom
    STA PTR_L
    LDA #>p3_shared_rom
    STA PTR_H

@do_copy_shared:
    LDY #$00
@cp_p3:
    LDA (PTR_L), Y
    STA $0300, Y
    INY
    BNE @cp_p3
    INC PTR_H
@cp_p7:
    LDA (PTR_L), Y
    STA $0700, Y
    INY
    BNE @cp_p7
    INC PTR_H
@cp_p6:
    LDA (PTR_L), Y
    STA $0620, Y
    INY
    CPY #$E0
    BNE @cp_p6

    ; --- 注入退出跳板 ($05D0) ---
    LDX #$00
copy_pad_exit:
    LDA pad_exit_src, x
    STA pad_exit_now_entry, x
    INX
    CPX #(pad_exit_end - pad_exit_src)
    BNE copy_pad_exit

    LDA #$00
    STA BUFFER_STATE
    STA PPU_CTRL_VAL
    STA PLAYER_STATE
    STA MODE_DIRTY
    STA SHUFFLE_DIRTY
    STA VBL_STAGE
    STA ELAPSED_SEC_L
    STA ELAPSED_SEC_H
    JSR calc_elapsed_tiles

    JSR draw_mode_text
    LDA #$00
    JSR update_status_ui
    JSR update_track_ui

    JSR safe_wait_vblank
    LDA PPU_CTRL_VAL
    STA PPU_CTRL
    LDA #$00
    STA PPU_SCROLL
    STA PPU_SCROLL
    LDA #%00001110
    STA PPU_MASK

    JMP menu_loop

; ==============================================================================
; 主菜单与待机/暂停事件循环
; ==============================================================================
menu_loop:
    JSR safe_wait_vblank
    JSR read_pad

    LDA PAD_STATE
    BEQ @skip_ent
    EOR FRAME_CNT
    CLC
    ADC RAND_SEED
    STA RAND_SEED
@skip_ent:

    ; --- SELECT: 切换播放模式 ---
    LDA PAD_STATE
    AND #%00100000
    BEQ @chk_up
    LDA PAD_STATE_OLD
    AND #%00100000
    BNE @chk_up
    JSR cycle_play_mode
    JMP menu_loop

    ; --- UP ($08): 上一首 (短按 + 长按0.5秒连切) ---
@chk_up:
    LDA PAD_STATE
    AND #%00001000
    BEQ @chk_down
    LDA PAD_STATE_OLD
    AND #%00001000
    BNE @chk_down
    LDA #$00
    STA WAS_PLAYING
    JMP handle_up_hold

    ; --- DOWN ($04): 下一首 (短按 + 长按0.5秒连切) ---
@chk_down:
    LDA PAD_STATE
    AND #%00000100
    BEQ @chk_a
    LDA PAD_STATE_OLD
    AND #%00000100
    BNE @chk_a
    LDA #$00
    STA WAS_PLAYING
    JMP handle_down_hold

    ; --- A ($80): 播放 / 从暂停续播 ---
@chk_a:
    LDA PAD_STATE
    AND #%10000000
    BEQ @chk_b
    LDA PAD_STATE_OLD
    AND #%10000000
    BNE @chk_b
    LDA PLAYER_STATE
    CMP #$02
    BEQ @do_resume
    JMP start_track_from_zero
@do_resume:
    JMP resume_play

    ; --- B ($40): 暂停状态下按 B 停止回待机 ---
@chk_b:
    LDA PAD_STATE
    AND #%01000000
    BEQ @loop_end
    LDA PAD_STATE_OLD
    AND #%01000000
    BNE @loop_end
    LDA PLAYER_STATE
    CMP #$02
    BNE @loop_end
    JMP stop_to_standby

@loop_end:
    JMP menu_loop

; ==============================================================================
; 上/下 长按连续切歌引擎 (0.5秒触发，约5首/秒，双缓冲无花屏)
; ==============================================================================
handle_up_hold:
    LDA #$00
    STA TEMP_D          ; 0 = UP (上一首)
    JMP ud_hold_common

handle_down_hold:
    LDA #$01
    STA TEMP_D          ; 1 = DOWN (下一首)

ud_hold_common:
    LDA WAS_PLAYING
    BNE @ud_step
    LDA PLAYER_STATE
    CMP #$02
    BNE @ud_step
    LDA #$00
    STA PLAYER_STATE
    JSR update_status_ui

@ud_step:
    LDA TEMP_D
    BNE @do_next
    JSR step_prev_track
    JMP @ud_refresh
@do_next:
    JSR step_next_track

@ud_refresh:
    LDA #$00
    STA ELAPSED_SEC_L
    STA ELAPSED_SEC_H
    JSR calc_elapsed_tiles
    JSR update_track_ui

    LDA #19
    STA HOLD_TIMER
@ud_wait_init:
    JSR safe_wait_vblank
    JSR read_pad
    LDA TEMP_D
    BNE @chk_hold_dn1
    LDA PAD_STATE
    AND #%00001000
    BEQ @ud_released
    BNE @ud_dec1
@chk_hold_dn1:
    LDA PAD_STATE
    AND #%00000100
    BEQ @ud_released
@ud_dec1:
    DEC HOLD_TIMER
    BNE @ud_wait_init

@ud_repeat_loop:
    LDA TEMP_D
    BNE @rep_next
    JSR step_prev_track
    JMP @rep_ui
@rep_next:
    JSR step_next_track
@rep_ui:
    LDA #$00
    STA ELAPSED_SEC_L
    STA ELAPSED_SEC_H
    JSR calc_elapsed_tiles
    JSR update_track_ui

    LDA SYS_REGION
    CMP #$01
    BEQ @rep_chk_pad
    JSR safe_wait_vblank
@rep_chk_pad:
    JSR read_pad
    LDA TEMP_D
    BNE @chk_hold_dn2
    LDA PAD_STATE
    AND #%00001000
    BNE @ud_repeat_loop
    BEQ @ud_released
@chk_hold_dn2:
    LDA PAD_STATE
    AND #%00000100
    BNE @ud_repeat_loop

@ud_released:
    LDA WAS_PLAYING
    BEQ @back_menu
    JMP start_track_from_zero
@back_menu:
    JMP menu_loop

; ==============================================================================
; 音频播放启动、续播与退出分发中心
; ==============================================================================
start_track_from_zero:
    LDA #$00
    STA ELAPSED_SEC_L
    STA ELAPSED_SEC_H
    JSR calc_pos_from_sec
    JSR safe_wait_vblank
    JSR dump_elapsed_time
    LDA PPU_CTRL_VAL
    STA PPU_CTRL
    LDA #$00
    STA PPU_SCROLL
    STA PPU_SCROLL

resume_play:
    LDA CURSOR_POS
    STA PLAYING_TRACK
    TAX
    LDA toc_end_l, X
    STA TARGET_BANK_L
    LDA toc_end_h, X
    STA TARGET_BANK_H

    ; 计算末 Bank (TARGET_BANK - 1) 及真实曲尾精确停播参数
    SEC
    LDA TARGET_BANK_L
    SBC #$01
    STA LAST_BANK_L
    LDA TARGET_BANK_H
    SBC #$00
    STA LAST_BANK_H

    LDA toc_end_page, X
    CMP #$C0
    BEQ @end_full_bank

    ; 曲尾落在末 Bank 中途：设置精确停止页与保护阈值
    STA TARGET_END_PAGE
    LDA #$01
    STA TARGET_END_FLG
    LDA TARGET_END_PAGE
    CMP #DEFAULT_HUB_LIMIT
    BCC @calc_end_hub
    LDA #DEFAULT_HUB_LIMIT
    BNE @set_end_hub
@calc_end_hub:
    SEC
    SBC #END_HUB_MARGIN
    CMP #$80
    BCS @set_end_hub
    LDA #$80
@set_end_hub:
    STA TARGET_END_HUB
    JMP @apply_cur_bank_end

@end_full_bank:
    LDA #FULL_BANK_WAIT_TARGET
    STA TARGET_END_PAGE
    LDA #DEFAULT_HUB_LIMIT
    STA TARGET_END_HUB
    LDA #$00
    STA TARGET_END_FLG

@apply_cur_bank_end:
    ; 检查当前起播/续播位置是否已在末 Bank 内
    LDA CURRENT_BANK_L
    CMP LAST_BANK_L
    BNE @not_in_last
    LDA CURRENT_BANK_H
    CMP LAST_BANK_H
    BNE @not_in_last
    LDA TARGET_END_PAGE
    STA WAIT_TARGET
    LDA TARGET_END_HUB
    STA HUB_LIMIT
    LDA TARGET_END_FLG
    STA STOP_FLAG
    JMP @load_p5_bank
@not_in_last:
    LDA #FULL_BANK_WAIT_TARGET
    STA WAIT_TARGET
    LDA #DEFAULT_HUB_LIMIT
    STA HUB_LIMIT
    LDA #$00
    STA STOP_FLAG

@load_p5_bank:
    ; 将 $0500 切 Bank 末页判定微程序载入 RAM (与 font_loader 分时复用)
    IF PAL_SHIFT_1C
    LDA SYS_REGION
    CMP #$01
    BNE @p5b_std
    LDA #<p5_bank_chk_s1_rom
    STA PTR_L
    LDA #>p5_bank_chk_s1_rom
    STA PTR_H
    JMP @p5b_copy
@p5b_std:
    ENDIF
    LDA #<p5_bank_chk_rom
    STA PTR_L
    LDA #>p5_bank_chk_rom
    STA PTR_H
@p5b_copy:
    LDY #$00
@p5b_loop:
    LDA (PTR_L), Y
    STA $0500, Y
    INY
    CPY #$D0
    BNE @p5b_loop

    LDA #$01
    STA PLAYER_STATE
    JSR update_status_ui

    ; 重置跨页跳转向量 ($0700) 及防花屏/按键标志
    LDA #$00
    STA $5A
    STA TMR_PENDING
    STA PAD_RELEASED
    STA MODE_DIRTY
    STA VBL_STAGE
    LDA #$07
    STA $5B
    JMP $005C           ; 跳转至零页热核 entry_{region}

stop_to_standby:
    LDA #$00
    STA PLAYER_STATE
    STA ELAPSED_SEC_L
    STA ELAPSED_SEC_H
    JSR calc_elapsed_tiles
    JSR safe_wait_vblank
    JSR dump_elapsed_time
    LDA PPU_CTRL_VAL
    STA PPU_CTRL
    LDA #$00
    STA PPU_SCROLL
    STA PPU_SCROLL
    LDA #$00
    JSR update_status_ui
    JMP menu_loop

; --- 从 RAM 播放引擎退出后的统一总控 ---
audio_exit_handler:
    JSR ramp_to_silence

    ; 若刚按过 SELECT 还未等到 VBlank 刷屏就被其他按键打断，立刻补刷模式文字
    LDA MODE_DIRTY
    BEQ @no_pending_mode
    LDA #$00
    STA MODE_DIRTY
    JSR draw_mode_text
@no_pending_mode:

    LDA EXIT_REASON
    BEQ handle_track_natural_end

    ; 保留触发退出的 TEMP_PAD，防止极短轻触在 1ms 软静音期间松开导致漏判
    LDA TEMP_PAD
    PHA
    JSR read_pad
    PLA
    LDX PAD_STATE
    BNE @pad_ready
    STA PAD_STATE
@pad_ready:

    ; B 键：立即停止回待机
    LDA PAD_STATE
    AND #%01000000
    BEQ @chk_play_a
    JMP stop_to_standby

    ; A 键：暂停 (保留当前播放指针与时间)
@chk_play_a:
    LDA PAD_STATE
    AND #%10000000
    BEQ @chk_play_sel
    LDA #$02
    STA PLAYER_STATE
    JSR update_status_ui
    JMP menu_loop

    ; SELECT 键兜底
@chk_play_sel:
    LDA PAD_STATE
    AND #%00100000
    BEQ @chk_play_up
    JSR cycle_play_mode
    JMP resume_play

    ; UP 键：切上一首 (支持长按连切，松手续播)
@chk_play_up:
    LDA PAD_STATE
    AND #%00001000
    BEQ @chk_play_dn
    LDA #$01
    STA WAS_PLAYING
    JMP handle_up_hold

    ; DOWN 键：切下一首 (支持长按连切，松手续播)
@chk_play_dn:
    LDA PAD_STATE
    AND #%00000100
    BEQ @chk_play_left
    LDA #$01
    STA WAS_PLAYING
    JMP handle_down_hold

    ; LEFT 键：静音快退 5 秒 (长按 1 秒节点连跳)
@chk_play_left:
    LDA PAD_STATE
    AND #%00000010
    BEQ @chk_play_right
    LDA #$01
    STA TEMP_D          ; 1 = 快退
    JMP handle_scrub_hold

    ; RIGHT 键：静音快进 5 秒 (长按 1 秒节点连跳)
@chk_play_right:
    LDA PAD_STATE
    AND #%00000001
    BEQ @false_alarm
    LDA #$00
    STA TEMP_D          ; 0 = 快进
    JMP handle_scrub_hold

@false_alarm:
    JMP resume_play

; --- 曲目自然播完后的 5 模式自动衔接 ---
handle_track_natural_end:
    LDA PLAY_MODE
    CMP #$02            ; 02: 单曲播放 -> 停止回待机
    BEQ @nat_stop_stay
    CMP #$03            ; 03: 单曲循环 -> 从头重播
    BEQ @nat_replay
    CMP #$00            ; 00: 顺序播放
    BEQ @nat_seq
    CMP #$04            ; 04: 随机播放
    BEQ @nat_rand

    ; 01: 循环播放
    JSR step_next_track
    JSR update_track_ui
    JMP start_track_from_zero

@nat_seq:
    INC CURSOR_POS
    LDA CURSOR_POS
    CMP #{TRACK_COUNT}
    BCC @nat_seq_play
    LDA #$00
    STA CURSOR_POS
    STA ELAPSED_SEC_L
    STA ELAPSED_SEC_H
    JSR calc_elapsed_tiles
    JSR update_track_ui
    JMP stop_to_standby
@nat_seq_play:
    JSR update_track_ui
    JMP start_track_from_zero

@nat_rand:
    JSR step_next_random_auto
    JSR update_track_ui
    JMP start_track_from_zero

@nat_stop_stay:
    JMP stop_to_standby
@nat_replay:
    JMP start_track_from_zero

; ==============================================================================
; 静音快进 / 快退引擎 (5秒连续结转，单曲循环首尾正反绕，长按1秒节点连跳)
; ==============================================================================
handle_scrub_hold:
    JSR sync_elapsed_from_digits
    JSR ensure_shuffle_ready

@scrub_do_step:
    LDA CURSOR_POS
    STA TEMP_E

    LDA TEMP_D
    BNE @do_rw_step
    JSR seek_forward_5s
    JMP @after_seek
@do_rw_step:
    JSR seek_rewind_5s

@after_seek:
    LDA PLAYER_STATE
    BNE @scrub_still_active
    LDA CURSOR_POS
    CMP TEMP_E
    BEQ @scrub_stop_only
    JSR update_track_ui
@scrub_stop_only:
    JMP stop_to_standby

@scrub_still_active:
    JSR calc_pos_from_sec
    LDA CURSOR_POS
    CMP TEMP_E
    BEQ @scrub_same_track
    JSR update_track_ui
    JMP @scrub_wait_1s
@scrub_same_track:
    JSR safe_wait_vblank
    JSR dump_elapsed_time
    LDA PPU_CTRL_VAL
    STA PPU_CTRL
    LDA #$00
    STA PPU_SCROLL
    STA PPU_SCROLL

@scrub_wait_1s:
    LDA SYS_REGION
    CMP #$01
    BEQ @set_50
    LDA #60
    BNE @store_ht
@set_50:
    LDA #50
@store_ht:
    STA HOLD_TIMER

@scrub_wait_loop:
    JSR safe_wait_vblank
    JSR read_pad
    LDA TEMP_D
    BNE @chk_rw_held
    LDA PAD_STATE
    AND #%00000001
    BEQ @scrub_done_resume
    BNE @scrub_dec
@chk_rw_held:
    LDA PAD_STATE
    AND #%00000010
    BEQ @scrub_done_resume
@scrub_dec:
    DEC HOLD_TIMER
    BNE @scrub_wait_loop
    JMP @scrub_do_step

@scrub_done_resume:
    JMP resume_play

; --- 快进 5 秒 (全模式连续结转，单曲循环按圆正绕) ---
seek_forward_5s:
    LDA #5
    STA SCRUB_REM
    LDA #32
    STA HOP_GUARD

@ff_loop:
    LDX CURSOR_POS
    SEC
    LDA track_tot_sec_l, X
    SBC ELAPSED_SEC_L
    STA TEMP_A
    LDA track_tot_sec_h, X
    SBC ELAPSED_SEC_H
    STA TEMP_B
    BCS @ff_left_ok
    LDA #$00
    STA TEMP_A
    JMP @ff_cross

@ff_left_ok:
    LDA TEMP_B
    BNE @ff_in_track
    LDA TEMP_A
    CMP SCRUB_REM
    BEQ @ff_cross
    BCC @ff_cross

@ff_in_track:
    CLC
    LDA ELAPSED_SEC_L
    ADC SCRUB_REM
    STA ELAPSED_SEC_L
    BCC @ff_done
    INC ELAPSED_SEC_H
@ff_done:
    RTS

@ff_cross:
    SEC
    LDA SCRUB_REM
    SBC TEMP_A
    STA SCRUB_REM

    LDA PLAY_MODE
    CMP #$02            ; 02: 单曲播放 -> 停止回本曲 00:00 待机
    BEQ @ff_stop_stay
    CMP #$03            ; 03: 单曲循环 -> 本曲首尾正绕结转余量
    BEQ @ff_wrap_same
    CMP #$00            ; 00: 顺序播放
    BEQ @ff_seq
    CMP #$04            ; 04: 随机播放
    BEQ @ff_rand

    ; 01: 循环播放
    JSR step_next_track
    JMP @ff_continue_carry

@ff_seq:
    INC CURSOR_POS
    LDA CURSOR_POS
    CMP #{TRACK_COUNT}
    BCC @ff_continue_carry
    LDA #$00
    STA CURSOR_POS
    STA ELAPSED_SEC_L
    STA ELAPSED_SEC_H
    STA PLAYER_STATE
    RTS

@ff_rand:
    JSR step_next_random_auto
    JMP @ff_continue_carry

@ff_stop_stay:
    LDA #$00
    STA ELAPSED_SEC_L
    STA ELAPSED_SEC_H
    STA PLAYER_STATE
    RTS

@ff_wrap_same:
@ff_continue_carry:
    LDA #$00
    STA ELAPSED_SEC_L
    STA ELAPSED_SEC_H
    LDA SCRUB_REM
    BEQ @ff_done
    DEC HOP_GUARD
    BEQ @ff_done
    JMP @ff_loop

; --- 快退 5 秒 (全模式连续结转：如 3s 快退 -> 上一首倒数 2s，单曲循环按圆反绕) ---
seek_rewind_5s:
    LDA ELAPSED_SEC_H
    BNE @rw_in_track
    LDA ELAPSED_SEC_L
    CMP #5
    BCC @rw_cross_start

@rw_in_track:
    SEC
    LDA ELAPSED_SEC_L
    SBC #5
    STA ELAPSED_SEC_L
    BCS @rw_done
    DEC ELAPSED_SEC_H
@rw_done:
    RTS

@rw_cross_start:
    ; 先扣除本曲已播秒数，余量 REM = 5 - ELAPSED_SEC_L
    SEC
    LDA #5
    SBC ELAPSED_SEC_L
    STA SCRUB_REM
    LDA #32
    STA HOP_GUARD

@rw_prev_loop:
    LDA PLAY_MODE
    CMP #$02            ; 02: 单曲播放 -> 锁在 00:00
    BEQ @rw_clamp_zero
    CMP #$03            ; 03: 单曲循环 -> 本曲首尾反绕结转余量
    BEQ @rw_land_prev
    CMP #$00            ; 00: 顺序播放 -> 首曲锁 00:00，其余退至上一首
    BEQ @rw_seq
    CMP #$04            ; 04: 随机播放
    BEQ @rw_rand

    ; 01: 循环播放
    JSR step_prev_track
    JMP @rw_land_prev

@rw_seq:
    LDA CURSOR_POS
    BEQ @rw_clamp_zero
    DEC CURSOR_POS
    JMP @rw_land_prev

@rw_rand:
    JSR step_prev_track
    JMP @rw_land_prev

@rw_clamp_zero:
    LDA #$00
    STA ELAPSED_SEC_L
    STA ELAPSED_SEC_H
    RTS

@rw_land_prev:
    LDX CURSOR_POS
    LDA track_tot_sec_h, X
    BNE @rw_sub_ok
    LDA track_tot_sec_l, X
    CMP SCRUB_REM
    BCS @rw_sub_ok

    SEC
    LDA SCRUB_REM
    SBC track_tot_sec_l, X
    STA SCRUB_REM
    DEC HOP_GUARD
    BEQ @rw_clamp_zero
    JMP @rw_prev_loop

@rw_sub_ok:
    SEC
    LDA track_tot_sec_l, X
    SBC SCRUB_REM
    STA ELAPSED_SEC_L
    LDA track_tot_sec_h, X
    SBC #$00
    STA ELAPSED_SEC_H
    RTS

; ==============================================================================
; 曲目索引步进、模式切换与延迟洗牌辅助子程序
; ==============================================================================
ensure_shuffle_ready:
    LDA SHUFFLE_DIRTY
    BEQ @esr_done
    LDA #$00
    STA SHUFFLE_DIRTY
    JSR generate_shuffle_list
    LDX #$00
@esr_find:
    LDA $0600, X
    CMP CURSOR_POS
    BEQ @esr_found
    INX
    CPX #{TRACK_COUNT}
    BNE @esr_find
@esr_found:
    STX SHUFFLE_IDX
@esr_done:
    RTS

cycle_play_mode:
    INC PLAY_MODE
    LDA PLAY_MODE
    CMP #$05
    BCC @m_ok
    LDA #$00
    STA PLAY_MODE
@m_ok:
    CMP #$04
    BNE @m_draw
    LDA #$01
    STA SHUFFLE_DIRTY
    JSR ensure_shuffle_ready
@m_draw:
    JMP draw_mode_text

step_prev_track:
    LDA PLAY_MODE
    CMP #$04
    BEQ @sp_rand
    LDA CURSOR_POS
    BEQ @sp_wrap
    DEC CURSOR_POS
    RTS
@sp_wrap:
    LDA #{TRACK_COUNT_MINUS_1}
    STA CURSOR_POS
    RTS
@sp_rand:
    JSR ensure_shuffle_ready
    LDA SHUFFLE_IDX
    BEQ @spr_wrap
    DEC SHUFFLE_IDX
    JMP @spr_apply
@spr_wrap:
    LDA #{TRACK_COUNT_MINUS_1}
    STA SHUFFLE_IDX
@spr_apply:
    LDX SHUFFLE_IDX
    LDA $0600, X
    STA CURSOR_POS
    RTS

step_next_track:
    LDA PLAY_MODE
    CMP #$04
    BEQ step_next_random_auto
    INC CURSOR_POS
    LDA CURSOR_POS
    CMP #{TRACK_COUNT}
    BCC @sn_ok
    LDA #$00
    STA CURSOR_POS
@sn_ok:
    RTS

step_next_random_auto:
    JSR ensure_shuffle_ready
    INC SHUFFLE_IDX
    LDA SHUFFLE_IDX
    CMP #{TRACK_COUNT}
    BCC @snr_apply
    LDA RAND_SEED
    EOR FRAME_CNT
    STA RAND_SEED
    JSR generate_shuffle_list
    LDA #{TRACK_COUNT}
    CMP #$02
    BCC @snr_apply
    LDA $0600
    CMP CURSOR_POS
    BNE @snr_apply
    INC SHUFFLE_IDX     ; 新一轮首曲与刚播完的曲目相同，直接跳至洗牌表下一首 ($0601)
@snr_apply:
    LDX SHUFFLE_IDX
    LDA $0600, X
    STA CURSOR_POS
    RTS

; ==============================================================================
; 秒数 <-> 物理 Bank/Page 精确换算 + 防爆音软静音
; ==============================================================================
ramp_to_silence:
    LDA LAST_DAC
    AND #$7F
@ramp_loop:
    CMP #$40
    BEQ @ramp_done
    BCC @ramp_up
    SEC
    SBC #$01
    JMP @ramp_out
@ramp_up:
    CLC
    ADC #$01
@ramp_out:
    STA $4011
    LDX #$04
@ramp_dly:
    DEX
    BNE @ramp_dly
    JMP @ramp_loop
@ramp_done:
    STA $4011
    STA LAST_DAC
    RTS

sync_elapsed_from_digits:
    LDA $33
    SEC
    SBC #$02
    LSR A
    STA DIG_M1
    LDA $35
    SEC
    SBC #$02
    LSR A
    STA DIG_M2
    LDA $37
    SEC
    SBC #$02
    LSR A
    STA DIG_S1
    LDA $39
    SEC
    SBC #$02
    LSR A
    STA DIG_S2

    LDA DIG_M1
    ASL A
    STA TEMP_A
    ASL A
    ASL A
    CLC
    ADC TEMP_A
    ADC DIG_M2
    STA TEMP_A

    LDA #$00
    STA ELAPSED_SEC_L
    STA ELAPSED_SEC_H
    LDX TEMP_A
    BEQ @add_sec
@m60_loop:
    CLC
    LDA ELAPSED_SEC_L
    ADC #60
    STA ELAPSED_SEC_L
    BCC @m60_nc
    INC ELAPSED_SEC_H
@m60_nc:
    DEX
    BNE @m60_loop

@add_sec:
    LDA DIG_S1
    ASL A
    STA TEMP_A
    ASL A
    ASL A
    CLC
    ADC TEMP_A
    ADC DIG_S2
    CLC
    ADC ELAPSED_SEC_L
    STA ELAPSED_SEC_L
    BCC @sync_done
    INC ELAPSED_SEC_H
@sync_done:
    RTS

calc_pos_from_sec:
    LDA #$00
    STA SEC_FRAC_ACC
    STA TEMP_A
    STA TEMP_B
    STA TEMP_C

    LDA ELAPSED_SEC_L
    STA PTR_L
    LDA ELAPSED_SEC_H
    STA PTR_H

    LDX #16
@mul_loop:
    LSR PTR_H
    ROR PTR_L
    BCC @mul_no_add
    CLC
    LDA TEMP_B
    ADC #PAGES_PER_SEC_FRAC
    STA TEMP_B
    LDA TEMP_C
    ADC #PAGES_PER_SEC_INT
    STA TEMP_C
@mul_no_add:
    ROR TEMP_C
    ROR TEMP_B
    ROR TEMP_A
    ROR SEC_FRAC_ACC
    DEX
    BNE @mul_loop

    CLC
    LDA TEMP_A
    ADC #$05
    STA TEMP_A
    BCC @p_nc1
    INC TEMP_B
    BNE @p_nc1
    INC TEMP_C
@p_nc1:

    LDA TEMP_A
    AND #$3F
    CMP #$38
    BCC @page_ok
    LDA #$37
@page_ok:
    ORA #$80
    STA CUR_PAGE
    LDA #$00
    STA CUR_OFF

    LDX #6
@shr6:
    LSR TEMP_C
    ROR TEMP_B
    ROR TEMP_A
    DEX
    BNE @shr6

    LDX CURSOR_POS
    CLC
    LDA toc_start_l, X
    ADC TEMP_A
    STA CURRENT_BANK_L
    LDA toc_start_h, X
    ADC TEMP_B
    STA CURRENT_BANK_H

    LDA CURRENT_BANK_H
    CMP toc_end_h, X
    BCC @bnk_ok
    BNE @bnk_clamp
    LDA CURRENT_BANK_L
    CMP toc_end_l, X
    BCC @bnk_ok
@bnk_clamp:
    SEC
    LDA toc_end_l, X
    SBC #$01
    STA CURRENT_BANK_L
    LDA toc_end_h, X
    SBC #$00
    STA CURRENT_BANK_H
    LDA #$B7
    STA CUR_PAGE
@bnk_ok:

    CLC
    LDA SEC_FRAC_ACC
    ADC #PAGES_PER_SEC_FRAC
    LDA CUR_PAGE
    AND #$3F
    ADC #PAGES_MOD64_PER_SEC
    STA NEXT_SEC_PAGE
    LDA CURRENT_BANK_L
    STA NEXT_SEC_BNK_L
    LDA NEXT_SEC_PAGE
    CMP #$40
    BCC @ns_nw
    SBC #$40
    STA NEXT_SEC_PAGE
    INC NEXT_SEC_BNK_L
@ns_nw:
    CLC
    LDA NEXT_SEC_BNK_L
    ADC #BANKS_PER_SEC
    STA NEXT_SEC_BNK_L
    CLC
    ADC #$01
    STA NEXT_SEC_BNK_P1

    LDA NEXT_SEC_PAGE
    ORA #$80
    STA NEXT_SEC_TRIG

    JMP calc_elapsed_tiles

calc_elapsed_tiles:
    LDA ELAPSED_SEC_L
    STA TEMP_A
    LDA ELAPSED_SEC_H
    STA TEMP_B
    LDX #$00
@div60:
    LDA TEMP_B
    BNE @sub60
    LDA TEMP_A
    CMP #60
    BCC @div60_done
@sub60:
    SEC
    LDA TEMP_A
    SBC #60
    STA TEMP_A
    BCS @sub60_nc
    DEC TEMP_B
@sub60_nc:
    INX
    JMP @div60
@div60_done:
    TXA
    LDX #$00
@m_div10:
    CMP #10
    BCC @m_div10_done
    SBC #10
    INX
    JMP @m_div10
@m_div10_done:
    STX DIG_M1
    STA DIG_M2

    LDA TEMP_A
    LDX #$00
@s_div10:
    CMP #10
    BCC @s_div10_done
    SBC #10
    INX
    JMP @s_div10
@s_div10_done:
    STX DIG_S1
    STA DIG_S2

    LDX DIG_M1
    LDY digit_tiles, X
    STY $33
    INY
    STY $34
    LDX DIG_M2
    LDY digit_tiles, X
    STY $35
    INY
    STY $36
    LDX DIG_S1
    LDY digit_tiles, X
    STY $37
    INY
    STY $38
    LDX DIG_S2
    LDY digit_tiles, X
    STY $39
    INY
    STY $3A
    RTS

; ==============================================================================
; UI 渲染与硬件基础子程序库
; ==============================================================================
safe_wait_vblank:
    BIT PPU_STATUS
@wv_loop:
    BIT PPU_STATUS
    BPL @wv_loop
    INC FRAME_CNT
    RTS

copy_main_font:
    LDA #<main_font_data
    STA PTR_L
    LDA #>main_font_data
    STA PTR_H
    LDX #$0B            ; 仅拷贝有效 176 Tile ($0B00 字节)，节省 1280B ROM
    LDY #$00
@copy_loop:
    LDA (PTR_L), Y
    STA PPU_DATA
    INY
    BNE @copy_loop
    INC PTR_H
    DEX
    BNE @copy_loop
    LDA #$00            ; 清零尾部动态字模区显存 ($0500 字节)
    LDX #$05
@zero_tail:
    STA PPU_DATA
    INY
    BNE @zero_tail
    DEX
    BNE @zero_tail
    RTS

digit_tiles:
    .byte $02, $04, $06, $08, $0A, $0C, $0E, $10, $12, $14

update_track_ui:
    ; 将动态字模加载器载入 $0500 (与播放态 $0500 末页检查分时复用)
    LDX #$00
@cp_fl:
    LDA font_loader_src, X
    STA $0500, X
    INX
    CPX #(font_loader_end - font_loader_src)
    BNE @cp_fl

    JSR $0500
    JSR calc_track_number_tiles
    JSR calc_track_time_tiles
    JSR safe_wait_vblank
    JSR dump_track_number
    JSR dump_elapsed_time
    JSR dump_track_time

    LDA BUFFER_STATE
    EOR #$01
    STA BUFFER_STATE
    BEQ @use_buf_0
    LDA #%00010000
    BNE @apply
@use_buf_0:
    LDA #%00000000
@apply:
    STA PPU_CTRL_VAL
    STA PPU_CTRL
    LDA #0
    STA PPU_SCROLL
    STA PPU_SCROLL
    RTS

calc_track_number_tiles:
    LDA CURSOR_POS
    CLC
    ADC #$01
    LDX #0
@tens1:
    CMP #10
    BCC @tens1_done
    SBC #10
    INX
    JMP @tens1
@tens1_done:
    LDY digit_tiles, X
    STY $23
    INY
    STY $24
    TAX
    LDY digit_tiles, X
    STY $25
    INY
    STY $26

    LDA #{TRACK_COUNT}
    LDX #0
@tens2:
    CMP #10
    BCC @tens2_done
    SBC #10
    INX
    JMP @tens2
@tens2_done:
    LDY digit_tiles, X
    STY $27
    INY
    STY $28
    TAX
    LDY digit_tiles, X
    STY $29
    INY
    STY $2A
    RTS

calc_track_time_tiles:
    LDX CURSOR_POS
    LDA track_time_m, X
    LDX #0
@m_tens:
    CMP #10
    BCC @m_tens_done
    SBC #10
    INX
    JMP @m_tens
@m_tens_done:
    LDY digit_tiles, X
    STY $2B
    INY
    STY $2C
    TAX
    LDY digit_tiles, X
    STY $2D
    INY
    STY $2E

    LDX CURSOR_POS
    LDA track_time_s, X
    LDX #0
@s_tens:
    CMP #10
    BCC @s_tens_done
    SBC #10
    INX
    JMP @s_tens
@s_tens_done:
    LDY digit_tiles, X
    STY $2F
    INY
    STY $30
    TAX
    LDY digit_tiles, X
    STY $31
    INY
    STY $32
    RTS

dump_track_number:
    LDA #$21
    STA PPU_ADDR
    LDA #$A9
    STA PPU_ADDR
    LDA $23
    STA PPU_DATA
    LDA $25
    STA PPU_DATA
    LDA #$00
    STA PPU_DATA
    LDA #$18
    STA PPU_DATA
    LDA #$00
    STA PPU_DATA
    LDA $27
    STA PPU_DATA
    LDA $29
    STA PPU_DATA

    LDA #$21
    STA PPU_ADDR
    LDA #$C9
    STA PPU_ADDR
    LDA $24
    STA PPU_DATA
    LDA $26
    STA PPU_DATA
    LDA #$00
    STA PPU_DATA
    LDA #$19
    STA PPU_DATA
    LDA #$00
    STA PPU_DATA
    LDA $28
    STA PPU_DATA
    LDA $2A
    STA PPU_DATA
    RTS

dump_elapsed_time:
    LDA #$21
    STA PPU_ADDR
    LDA #$69
    STA PPU_ADDR
    LDA $33
    STA PPU_DATA
    LDA $35
    STA PPU_DATA
    LDA #$16
    STA PPU_DATA
    LDA $37
    STA PPU_DATA
    LDA $39
    STA PPU_DATA

    LDA #$21
    STA PPU_ADDR
    LDA #$89
    STA PPU_ADDR
    LDA $34
    STA PPU_DATA
    LDA $36
    STA PPU_DATA
    LDA #$17
    STA PPU_DATA
    LDA $38
    STA PPU_DATA
    LDA $3A
    STA PPU_DATA
    RTS

dump_track_time:
    LDA #$21
    STA PPU_ADDR
    LDA #$71
    STA PPU_ADDR
    LDA $2B
    STA PPU_DATA
    LDA $2D
    STA PPU_DATA
    LDA #$16
    STA PPU_DATA
    LDA $2F
    STA PPU_DATA
    LDA $31
    STA PPU_DATA

    LDA #$21
    STA PPU_ADDR
    LDA #$91
    STA PPU_ADDR
    LDA $2C
    STA PPU_DATA
    LDA $2E
    STA PPU_DATA
    LDA #$17
    STA PPU_DATA
    LDA $30
    STA PPU_DATA
    LDA $32
    STA PPU_DATA
    RTS

draw_mode_text:
    JSR safe_wait_vblank
    LDA PLAY_MODE
    ASL A
    ASL A
    ASL A
    ASL A
    TAX

    LDA #$22
    STA PPU_ADDR
    LDA #$29
    STA PPU_ADDR
    LDY #0
@loop1:
    LDA mode_text_data, X
    STA PPU_DATA
    INX
    INY
    CPY #8
    BNE @loop1

    LDA #$22
    STA PPU_ADDR
    LDA #$49
    STA PPU_ADDR
    LDY #0
@loop2:
    LDA mode_text_data, X
    STA PPU_DATA
    INX
    INY
    CPY #8
    BNE @loop2

    LDA PPU_CTRL_VAL
    STA PPU_CTRL
    LDA #0
    STA PPU_SCROLL
    STA PPU_SCROLL
    RTS

update_status_ui:
    STA TEMP_OR
    JSR safe_wait_vblank
    LDA TEMP_OR
    CMP #$01
    BEQ stat_playing
    CMP #$02
    BEQ stat_paused

stat_standby:
    LDX #0
    JMP draw_stat_text
stat_playing:
    LDX #4
    JMP draw_stat_text
stat_paused:
    LDX #8

draw_stat_text:
    LDA #$21
    STA PPU_ADDR
    LDA #$E9
    STA PPU_ADDR
    LDY #0
@loop3:
    LDA stat_text_data, X
    STA PPU_DATA
    INX
    INY
    CPY #4
    BNE @loop3

    LDA #$22
    STA PPU_ADDR
    LDA #$09
    STA PPU_ADDR

    LDA TEMP_OR
    CMP #$01
    BEQ @play_bot
    CMP #$02
    BEQ @pause_bot
    LDX #12
    JMP @do_bot
@play_bot:
    LDX #16
    JMP @do_bot
@pause_bot:
    LDX #20
@do_bot:
    LDY #0
@loop4:
    LDA stat_text_data, X
    STA PPU_DATA
    INX
    INY
    CPY #4
    BNE @loop4

    LDA PPU_CTRL_VAL
    STA PPU_CTRL
    LDA #0
    STA PPU_SCROLL
    STA PPU_SCROLL
    RTS

read_pad:
    LDA PAD_STATE
    STA PAD_STATE_OLD
    LDA #$01
    STA $4016
    LDA #$00
    STA $4016
    LDX #$08
    LDA #$00
    STA TEMP_PAD
pad_loop:
    LDA $4016
    LSR A
    ROL TEMP_PAD
    DEX
    BNE pad_loop
    LDA TEMP_PAD
    STA PAD_STATE
    RTS

unlocker_src:
    LDA #$00
    STA $5002
    STA $5003
    STA $5004
    STA $5005
    STA $5006
    LDA #$0A
    STA $5007
    LDX #$FF
settle_delay:
    DEX
    BNE settle_delay
    LDA #$00
    STA $5000
    STA $5001
    RTS
unlocker_end:

font_loader_src:
    LDX CURSOR_POS
    LDA toc_start_h, X
    PHA
    LDA toc_start_l, X
    TAY
    PLA

    STA $5000
    STY $5001

    LDA BUFFER_STATE
    BEQ @to_buf_0
    LDA #$0A
    BNE @set_dest
@to_buf_0:
    LDA #$1A
@set_dest:
    STA PPU_ADDR_DEST_H
    LDA #$80
    STA PPU_ADDR_DEST_L

    LDA #$00
    STA PTR_L
    LDA #$80
    STA PTR_H

    BIT PPU_STATUS      ; 清除播放期间残留的旧 VBlank 标志，杜绝跨曲花屏
    LDX #10
@chunk_loop:
@wv_loop:
    BIT PPU_STATUS
    BPL @wv_loop

    LDA PPU_ADDR_DEST_H
    STA PPU_ADDR
    LDA PPU_ADDR_DEST_L
    STA PPU_ADDR

    LDY #0
@copy_128:
    LDA (PTR_L), Y
    STA PPU_DATA
    INY
    LDA (PTR_L), Y
    STA PPU_DATA
    INY
    LDA (PTR_L), Y
    STA PPU_DATA
    INY
    LDA (PTR_L), Y
    STA PPU_DATA
    INY
    CPY #128
    BNE @copy_128

    CLC
    LDA PTR_L
    ADC #128
    STA PTR_L
    BCC @skip_inc_h
    INC PTR_H
@skip_inc_h:

    CLC
    LDA PPU_ADDR_DEST_L
    ADC #128
    STA PPU_ADDR_DEST_L
    BCC @skip_inc_dest_h
    INC PPU_ADDR_DEST_H
@skip_inc_dest_h:

    LDA PPU_CTRL_VAL
    STA $2000
    LDA #0
    STA $2005
    STA $2005

    DEX
    BNE @chunk_loop

    LDA #$00
    STA $5000
    STA $5001
    RTS
font_loader_end:

pad_exit_src:
    LDA ($51), Y
    STA LAST_DAC
    LDA $52
    STA CUR_PAGE
    STY CUR_OFF
    LDA #$01
    STA EXIT_REASON
    LDA #$00
    STA $5000
    STA $5001
    JMP audio_exit_handler
pad_exit_end:

; ==============================================================================
; 多制式零页热核 + 页内极速按键 + 双沿防花屏流水线注入区
; ==============================================================================
{MULTI_REGION_ENGINES}

; ==============================================================================
; 8位真随机数发生器 (LFSR) 与 Fisher-Yates 洗牌算法
; ==============================================================================
generate_shuffle_list:
    LDX #$00
@init_loop:
    TXA
    STA $0600, X
    INX
    CPX #{TRACK_COUNT}
    BNE @init_loop

    LDX #{TRACK_COUNT_MINUS_1}
    BEQ @done

@shuffle_loop:
@roll:
    LDA RAND_SEED
    BNE @do_xorshift
    LDA FRAME_CNT
    BNE @set_seed
    LDA #$A5
@set_seed:
    STA RAND_SEED
@do_xorshift:
    LDA RAND_SEED
    ASL A
    EOR RAND_SEED
    STA RAND_SEED
    LSR A
    EOR RAND_SEED
    STA RAND_SEED
    ASL A
    ASL A
    EOR RAND_SEED
    STA RAND_SEED
    AND mask_table, X
    STA TEMP_RAND
    TXA
    CMP TEMP_RAND
    BCC @roll

    LDY TEMP_RAND
    LDA $0600, X
    PHA
    LDA $0600, Y
    STA $0600, X
    PLA
    STA $0600, Y

    DEX
    BNE @shuffle_loop
@done:
    LDA #$00
    STA SHUFFLE_IDX
    RTS

mask_table:
    .byte $00, $01, $03, $03, $07, $07, $07, $07
    .byte $0F, $0F, $0F, $0F, $0F, $0F, $0F, $0F
    .dsb 16, $1F

palette_data:
    .byte $11,$30,$30,$30
    .byte $11,$2A,$2A,$2A
    .byte $11,$28,$28,$28
    .byte $11,$30,$30,$30
    .byte $11,$30,$30,$30
    .byte $11,$2A,$2A,$2A
    .byte $11,$28,$28,$28
    .byte $11,$30,$30,$30

stat_text_data:
    .byte $6C, $6D, $70, $71    ; 待机
    .byte $64, $65, $68, $69    ; 播放
    .byte $9C, $9D, $74, $75    ; 暂停
    .byte $6E, $6F, $72, $73    ; 待机
    .byte $66, $67, $6A, $6B    ; 播放
    .byte $9E, $9F, $76, $77    ; 暂停

mode_text_data:
    ; 00: 顺序播放
    .byte $80,$81, $84,$85, $64,$65, $68,$69
    .byte $82,$83, $86,$87, $66,$67, $6A,$6B
    ; 01: 循环播放
    .byte $88,$89, $8C,$8D, $64,$65, $68,$69
    .byte $8A,$8B, $8E,$8F, $66,$67, $6A,$6B
    ; 02: 单曲播放
    .byte $7C,$7D, $4C,$4D, $64,$65, $68,$69
    .byte $7E,$7F, $4E,$4F, $66,$67, $6A,$6B
    ; 03: 单曲循环
    .byte $7C,$7D, $4C,$4D, $88,$89, $8C,$8D
    .byte $7E,$7F, $4E,$4F, $8A,$8B, $8E,$8F
    ; 04: 随机播放
    .byte $A4,$A5, $70,$71, $64,$65, $68,$69
    .byte $A6,$A7, $72,$73, $66,$67, $6A,$6B

boot_nametable_data:
{BOOT_NAMETABLE_DATA}

main_nametable_data:
    .dsb 96, $00

    ; Row 3: M342 7BIT PCM 音频播放器
    .dsb 4, $00
    .byte $2E,$08,$0A,$06, $00, $10,$28,$34,$2A, $00, $30,$32,$2E, $00, $90,$91, $94,$95, $64,$65, $68,$69, $98,$99
    .dsb 4, $00

    ; Row 4
    .dsb 4, $00
    .byte $2F,$09,$0B,$07, $00, $11,$29,$35,$2B, $00, $31,$33,$2F, $00, $92,$93, $96,$97, $66,$67, $6A,$6B, $9A,$9B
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

toc_start_l:  .byte {TOC_START_L}
toc_start_h:  .byte {TOC_START_H}
toc_end_l:    .byte {TOC_END_L}
toc_end_h:    .byte {TOC_END_H}
toc_end_page: .byte {TOC_END_PAGE}

{TRACK_PTRS_L}
{TRACK_PTRS_H}
{TRACK_TOT_SEC_L}
{TRACK_TOT_SEC_H}

boot_font_data:
    .incbin "boot_font.chr", 0, $0E00
main_font_data:
    .incbin "main_font.chr", 0, $0B00

    .pad $BFFA
    .word 0
    .word START
    .word 0