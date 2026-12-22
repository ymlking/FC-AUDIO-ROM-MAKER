; ==============================================================================
; m342_7bpcm_main.asm - Mapper 342 单曲 7-bit PCM (0爆音零页热核 + 跨页流水线)
; ==============================================================================

PPU_CTRL   = $2000
PPU_MASK   = $2001
PPU_STATUS = $2002
PPU_ADDR   = $2006
PPU_DATA   = $2007

PTR_L       = $00
PTR_H       = $01
DDA_ACC     = $10
REGION_FLAG = $17       ; 0=NTSC, 1=PAL, 2=Dendy

PLAY_BANKS_L = {PLAY_BANKS_L}
PLAY_BANKS_H = {PLAY_BANKS_H}

.base $8000

START:
    SEI
    CLD
    LDX #$40
    STX $4017
    LDX #$FF
    TXS
    INX
    STX PPU_CTRL
    STX PPU_MASK
    STX $4010
    STX $4015

    LDA #$40
    STA $4011

vblankwait1:
    BIT PPU_STATUS
    BPL vblankwait1

    ; 拷贝硬件解锁代码至 RAM $0200 并执行
    LDX #$00
copy_unlocker:
    LDA unlocker_src, X
    STA $0200, X
    INX
    CPX #(unlocker_end - unlocker_src)
    BNE copy_unlocker
    JSR $0200

    ; 清空全段 RAM
    LDX #$00
clear_ram:
    LDA #$00
    STA $0000, X
    STA $0100, X
    STA $0200, X
    STA $0300, X
    STA $0400, X
    STA $0500, X
    STA $0600, X
    STA $0700, X
    INX
    BNE clear_ram

vblankwait2:
    BIT PPU_STATUS
    BPL vblankwait2

    ; 硬件制式测速侦测 (强制页内对齐，杜绝跨页误判)
WaitVblank3:
    BIT PPU_STATUS
    BPL WaitVblank3
    LDY #$00
    LDX #$00
    .align 16, $EA
MeasureSpeed:
    INX
    BNE SkipY
    INY
SkipY:
    BIT PPU_STATUS
    BPL MeasureSpeed

    CPY #$0B
    BCS SetDendy
    CPY #$0A
    BCS SetPAL
SetNTSC:
    LDA #$00
    STA REGION_FLAG
    JMP RegionDone
SetPAL:
    LDA #$01
    STA REGION_FLAG
    JMP RegionDone
SetDendy:
    LDA #$02
    STA REGION_FLAG

RegionDone:
    LDA #$00
    STA DDA_ACC

    ; 开机制式纯色闪屏反馈
    LDA PPU_STATUS
    LDA #$3F
    STA PPU_ADDR
    LDA #$00
    STA PPU_ADDR

    LDA REGION_FLAG
    CMP #$01
    BEQ FlashPAL
    CMP #$02
    BEQ FlashDendy
FlashNTSC:
    LDA #$14
    BNE FlashWrite
FlashPAL:
    LDA #$1A
    BNE FlashWrite
FlashDendy:
    LDA #$27
FlashWrite:
    STA PPU_DATA

    LDA #$00
    STA PPU_ADDR
    STA PPU_ADDR

    LDY #$28
WaitFlash:
    BIT PPU_STATUS
    BPL WaitFlash
    DEY
    BNE WaitFlash

    ; 清空 OAM / VRAM / 属性表
    LDA #$00
    STA $2003
    LDA #$FF
    LDX #$00
clear_oam:
    STA $2004
    DEX
    BNE clear_oam

    LDA PPU_STATUS
    LDA #$20
    STA PPU_ADDR
    LDA #$00
    STA PPU_ADDR
    LDX #$10
    LDY #$00
    LDA #$20
clear_vram:
    STA PPU_DATA
    INY
    BNE clear_vram
    DEX
    BNE clear_vram

    LDA PPU_STATUS
    LDA #$23
    STA PPU_ADDR
    LDA #$C0
    STA PPU_ADDR
    LDX #$40
    LDA #$00
clear_attr:
    STA PPU_DATA
    DEX
    BNE clear_attr

    ; 写入 8KB 字模至 CHR-RAM
    LDA PPU_STATUS
    LDA #$00
    STA PPU_ADDR
    STA PPU_ADDR
    LDA #<font_data
    STA PTR_L
    LDA #>font_data
    STA PTR_H
    LDX #$20
    LDY #$00
copy_chr:
    LDA (PTR_L), Y
    STA PPU_DATA
    INY
    BNE copy_chr
    INC PTR_H
    DEX
    BNE copy_chr

    ; 加载调色板
    LDA PPU_STATUS
    LDA #$3F
    STA PPU_ADDR
    LDA #$00
    STA PPU_ADDR
    LDX #$00
load_palette:
    LDA palette_data, X
    STA PPU_DATA
    INX
    CPX #$20
    BNE load_palette

    ; 写入 UI 画面
    LDA PPU_STATUS
    LDA #$20
    STA PPU_ADDR
    LDA #$00
    STA PPU_ADDR
    LDA #<ScreenData
    STA PTR_L
    LDA #>ScreenData
    STA PTR_H
    LDX #$04
    LDY #$00
load_text:
    LDA (PTR_L), Y
    STA PPU_DATA
    INY
    BNE load_text
    INC PTR_H
    DEX
    BNE load_text

    LDA PPU_STATUS
    LDA #$00
    STA $2005
    STA $2005
    LDA #%00000000
    STA PPU_CTRL
    LDA #%00001110
    STA PPU_MASK

    ; 拷贝常驻 RAM 蹦床至 $0200 (负责切回 Bank 0 / 切入 Bank 8)
    LDX #$00
copy_tramp:
    LDA trampoline_rom, X
    STA $0200, X
    INX
    CPX #(trampoline_end - PlayOver)
    BNE copy_tramp

; --- 装填当前制式的零页热核($0050)与跨页流水线($0300)并启动播放 ---
StartAudio:
    LDA REGION_FLAG
    CMP #$01
    BEQ @load_pal
    CMP #$02
    BEQ @load_dendy
@load_ntsc:
    LDA #<m342_ntsc_zp_rom
    STA PTR_L
    LDA #>m342_ntsc_zp_rom
    STA PTR_H
    JMP @do_copy
@load_pal:
    LDA #<m342_pal_zp_rom
    STA PTR_L
    LDA #>m342_pal_zp_rom
    STA PTR_H
    JMP @do_copy
@load_dendy:
    LDA #<m342_dendy_zp_rom
    STA PTR_L
    LDA #>m342_dendy_zp_rom
    STA PTR_H
@do_copy:
    LDY #$00
@cp_zp:
    LDA (PTR_L), Y
    STA $0050, Y
    INY
    CPY #$70
    BNE @cp_zp

    CLC
    LDA PTR_L
    ADC #$70
    STA PTR_L
    BCC @nc
    INC PTR_H
@nc:
    LDY #$00
@cp_p3:
    LDA (PTR_L), Y
    STA $0300, Y
    INY
    BNE @cp_p3

    JMP LaunchAudio

; ------------------------------------------------------------------------------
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

trampoline_rom:
.base $0200
PlayOver:
    LDA #$00
    STA $5000
    STA $5001
    JMP StartAudio
LaunchAudio:
    LDA #$00
    STA $10
    STA $12
    STA $13
    STA $5000
    LDA #$08
    STA $11
    STA $5001
    LDY #$00
    JMP $0050
trampoline_end:
.base trampoline_rom + (trampoline_end - PlayOver)

; --- Python 注入三制式零页热核 + 跨页流水线 ---
{SINGLE_PCM_ENGINES}

palette_data:
    .byte $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30
    .byte $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30

ScreenData:
    .incbin "temp_screen.bin"

font_data:
    .incbin "temp_font.chr"

    .pad $BFFA, $00
    .word 0
    .word START
    .word 0