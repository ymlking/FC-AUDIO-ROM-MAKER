; ==============================================================================
; m682_7bpcm_15MB.asm - Mapper 682 (Rainbow) 15MB (7.5MB PRG + 7.5MB CHR)
; 单曲 7-bit PCM (PRG+CHR 0周期无缝交接)
; ==============================================================================
 .byte "NES", $1A
 .byte $E0       ; PRG LSB: 480 * 16KB = 7680KB = 7.5MB ($01E0)
 .byte $C0       ; CHR LSB: 960 * 8KB  = 7680KB = 7.5MB ($03C0)
 .byte $A0       ; Mapper 682 ($2AA) 低4位=$A, 水平镜像
 .byte $A8       ; Mapper 682 中4位=$A, NES 2.0 标识=$8
 .byte $02       ; Mapper 682 高4位=$2, Submapper=0
 .byte $31       ; CHR MSB=$3, PRG MSB=$1
 .byte $00, $00, $00, $00, $00, $00

; ==============================================================================
; PRG 系统代码区 (前 32KB: Bank 0 留空 + Bank 1 映射至 $C000-$FFFF)
; Rainbow 上电默认 32KB Mode 0 Bank 0，可直接命中 $FFFC 复位向量
; ==============================================================================
 .base $8000
 .pad $C000, $00
 .base $C000

PRG_STOP_L = {PRG_STOP_L}
PRG_STOP_H = {PRG_STOP_H}
CHR_STOP_L = {CHR_STOP_L}
CHR_STOP_H = {CHR_STOP_H}

DDA_ACC     = $10
REGION_FLAG = $17       ; 0=NTSC, 1=PAL, 2=Dendy

ResetProcess:
    SEI
    CLD
    LDX #$FF
    TXS
    LDA #$00
    STA $2000
    STA $2001
    STA $4010
    LDA #$40
    STA $4017
    LDA #$0F
    STA $4015
    LDA #$40
    STA $4011

    ; --- Rainbow Mapper 682 硬件初始化 ---
    ; 锁定 $C000-$FFFF 为 16KB Bank 1 ($0001), 再安全切入 PRG Mode 1 (16K+16K)
    LDA #$00
    STA $410C
    LDA #$01
    STA $411C
    LDA #$01
    STA $4100

    ; $8000-$BFFF -> PRG Bank 2; PPU $0000-$1FFF -> CHR Mode 0 (8K) Bank 0
    LDA #$00
    STA $4108
    LDA #$02
    STA $4118
    LDA #$00
    STA $4120
    STA $4130
    STA $4140

WaitVblank1:
    BIT $2002
    BPL WaitVblank1
WaitVblank2:
    BIT $2002
    BPL WaitVblank2

RamInit:
    LDX #$00
    TXA
    STA $00
    STA $01
    LDY #$00
RamInitSet:
    STA ($00), Y
    INY
    BNE RamInitSet
    INC $01
    INX
    CPX #$08
    BCC RamInitSet

    LDA #$00
    STA DDA_ACC

    ; 硬件制式测速侦测 (强制页内对齐，杜绝跨页误判)
WaitVblank3:
    BIT $2002
    BPL WaitVblank3
    LDY #$00
    LDX #$00
    .align 16, $EA
MeasureSpeed:
    INX
    BNE SkipY
    INY
SkipY:
    BIT $2002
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
    LDA #$3F
    STA $2006
    LDA #$00
    STA $2006

    LDA REGION_FLAG
    CMP #$01
    BEQ @PalColor
    CMP #$02
    BEQ @DendyColor
@NtscColor:
    LDA #$14
    BNE @WriteColor
@PalColor:
    LDA #$1A
    BNE @WriteColor
@DendyColor:
    LDA #$27
@WriteColor:
    STA $2007

    LDA #$00
    STA $2006
    STA $2006

    LDX #15
FlashDelayLoop:
    BIT $2002
    BPL FlashDelayLoop
    DEX
    BNE FlashDelayLoop

    LDA #$00
    STA $2001

PaletteClear:
    LDA #$3F
    STA $2006
    LDA #$00
    STA $2006
    LDX #$00
PaletteClearSet:
    LDA PaletteData, X
    STA $2007
    INX
    CPX #$20
    BCC PaletteClearSet
    JSR ClearScreen
    JSR WriteText

; --- PRG+CHR 双通道一次装载入口 (0周期无缝交接) ---
PrgInit:
    LDA #$00
    STA $4108
    STA DDA_ACC
    STA $12             ; PRG Bank_H = 0
    LDA #$02
    STA $4118
    STA $11             ; PRG Bank_L = 2 (音频起始 Bank)
    LDA #$00
    STA $13
    STA $14

    LDA REGION_FLAG
    CMP #$01
    BEQ @load_pal
    CMP #$02
    BEQ @load_dendy
@load_ntsc:
    LDA #<m682d_ntsc_zp_rom
    STA $00
    LDA #>m682d_ntsc_zp_rom
    STA $01
    JMP @do_copy
@load_pal:
    LDA #<m682d_pal_zp_rom
    STA $00
    LDA #>m682d_pal_zp_rom
    STA $01
    JMP @do_copy
@load_dendy:
    LDA #<m682d_dendy_zp_rom
    STA $00
    LDA #>m682d_dendy_zp_rom
    STA $01
@do_copy:
    LDY #$00
@cp_zp:
    LDA ($00), Y
    STA $0050, Y
    INY
    CPY #$70
    BNE @cp_zp

    CLC
    LDA $00
    ADC #$70
    STA $00
    BCC @nc
    INC $01
@nc:
    LDY #$00
@cp_p3:
    LDA ($00), Y
    STA $0300, Y
    INY
    BNE @cp_p3
    INC $01
@cp_p4:
    LDA ($00), Y
    STA $0400, Y
    INY
    BNE @cp_p4

    LDX #$00
    LDY #$00
    JMP $0050

PlayOver:
WaitVblankLoop:
    BIT $2002
    BPL WaitVblankLoop
    LDA #$00
    STA $4130
    STA $4140
    STA $2006
    STA $2006
    STA $2005
    STA $2005
    LDA #$0E
    STA $2001
    JMP PrgInit

; --- Python 注入 PRG+CHR 双通道0周期无缝引擎 ---
{SINGLE_PCM_DUAL_ENGINES}

ClearScreen:
    LDA $2002
    LDA #$20
    STA $2006
    LDA #$00
    STA $2006
    LDX #$00
    LDY #$00
ClearScreenLoop:
    LDA #$20
    CPX #$03
    BCC WriteTile
    CPY #$C0
    BCC WriteTile
    LDA #$00
WriteTile:
    STA $2007
    INY
    BNE ClearScreenLoop
    INX
    CPX #$04
    BNE ClearScreenLoop
    RTS

WriteText:
    LDA $2002
    LDA #$20
    STA $2006
    LDA #$00
    STA $2006
    LDA #<ScreenData
    STA $00
    LDA #>ScreenData
    STA $01
    LDX #$04
    LDY #$00
WriteTextLoop:
    LDA ($00), Y
    STA $2007
    INY
    BNE WriteTextLoop
    INC $01
    DEX
    BNE WriteTextLoop
WaitVblank3_UI:
    BIT $2002
    BPL WaitVblank3_UI
    LDA #$00
    STA $2005
    STA $2005
    LDA #$0E
    STA $2001
    LDA #$00
    STA $2000
    RTS

PaletteData:
    .byte $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30
    .byte $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30

ScreenData:
    .incbin "temp_screen.bin"

NmiProcess:
    RTI

    .pad $FFFA, $FF
NMI:
    .word NmiProcess
RESET:
    .word ResetProcess
IRQ:
    .word NmiProcess

; ==============================================================================
; PRG 音频数据区 (Bank 2 ~ 479, 共 478 * 16KB = 7648KB)
; ==============================================================================
 .incbin "temp_prg_audio.bin"

; ==============================================================================
; CHR 数据区: Bank 0 = 8KB 字模, Bank 1 ~ 959 = 7672KB 音频
; ==============================================================================
 .base $0000
 .incbin "temp_font.chr"
 .incbin "temp_chr_audio.bin"
