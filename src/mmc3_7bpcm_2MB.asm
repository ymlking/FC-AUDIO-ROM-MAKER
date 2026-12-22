; ==============================================================================
; mmc3_7bpcm_2MB.asm - Mapper 4 (MMC3) 2MB 单曲 7-bit PCM (0爆音零页流水线)
; ==============================================================================
 .byte "NES", $1A
 .byte $80       ; PRG LSB: $80 (128 * 16KB = 2048KB = 2MB PRG)
 .byte $01       ; CHR LSB: $01 (1 * 8KB = 8KB CHR)
 .byte $40       ; Mapper 4 (MMC3), 水平镜像
 .byte $00
 .byte $00, $00, $00, $00, $00, $00, $00, $00

 .incbin "temp_prg_audio.bin"

 .base $E000

END_BANK = {END_BANK}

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

PortInit:
    LDA #$00
    STA $E000
    LDA #$01
    STA $A000

    LDA #$00
    STA $8000
    LDA #$00
    STA $8001
    LDA #$01
    STA $8000
    LDA #$02
    STA $8001
    LDA #$02
    STA $8000
    LDA #$00
    STA $8001
    LDA #$03
    STA $8000
    LDA #$01
    STA $8001
    LDA #$04
    STA $8000
    LDA #$02
    STA $8001
    LDA #$05
    STA $8000
    LDA #$03
    STA $8001

    JSR WriteText

; --- 启动播放 / 循环回绕入口 ---
PlayOver:
    LDA #$06
    STA $8000
    LDA #$00
    STA $8001
    STA DDA_ACC

    LDA REGION_FLAG
    CMP #$01
    BEQ @load_pal
    CMP #$02
    BEQ @load_dendy
@load_ntsc:
    LDA #<mmc3_ntsc_zp_rom
    STA $00
    LDA #>mmc3_ntsc_zp_rom
    STA $01
    JMP @do_copy
@load_pal:
    LDA #<mmc3_pal_zp_rom
    STA $00
    LDA #>mmc3_pal_zp_rom
    STA $01
    JMP @do_copy
@load_dendy:
    LDA #<mmc3_dendy_zp_rom
    STA $00
    LDA #>mmc3_dendy_zp_rom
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

    LDX #$00
    LDY #$00
    JMP $0050

; --- Python 注入三制式零页热核 + 跨页流水线 ---
{SINGLE_PCM_ENGINES}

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
    LDA #$10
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

 .base $0000
 .incbin "temp_font.chr"