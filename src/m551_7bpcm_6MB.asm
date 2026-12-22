; ==============================================================================
; m551_7bpcm_6MB.asm - Mapper 551 6MB 单曲 7-bit PCM (PRG+CHR 0周期无缝 + RAM蹦床)
; ==============================================================================
 .byte "NES", $1A
 .byte ${PRG_LSB}
 .byte ${CHR_LSB}
 .byte $70
 .byte $28
 .byte $02
 .byte ${ROM_MSB}
 .byte $00
 .byte $00
 .byte $00
 .byte $00
 .byte $00
 .byte $00

 .base $8000
 .pad $C000, $00
 .base $C000

END_BANK     = {END_BANK}
CHR_END_BANK = {CHR_END_BANK}
DDA_ACC      = $10
REGION_FLAG  = $17       ; 0=NTSC, 1=PAL, 2=Dendy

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
    STA $4800
    STA $4803
    JSR WriteText

    ; 拷贝常驻 RAM 蹦床至 $0200 (安全切入/切出 32KB 音频 Bank)
    LDX #$00
@cp_tramp:
    LDA trampoline_rom, X
    STA $0200, X
    INX
    CPX #(trampoline_end - PlayOver)
    BNE @cp_tramp

; --- 恢复画面并一次性装填 PRG+CHR 双通道引擎 ($0050/$0300/$0400) ---
ReloadAndPlay:
@wv_over:
    BIT $2002
    BPL @wv_over
    LDA #$00
    STA $4803
    STA $2000
    STA $2006
    STA $2006
    STA $2005
    STA $2005
    LDA #$0E
    STA $2001

    LDA REGION_FLAG
    CMP #$01
    BEQ @load_pal
    CMP #$02
    BEQ @load_dendy
@load_ntsc:
    LDA #<m551d_ntsc_zp_rom
    STA $00
    LDA #>m551d_ntsc_zp_rom
    STA $01
    JMP @do_copy
@load_pal:
    LDA #<m551d_pal_zp_rom
    STA $00
    LDA #>m551d_pal_zp_rom
    STA $01
    JMP @do_copy
@load_dendy:
    LDA #<m551d_dendy_zp_rom
    STA $00
    LDA #>m551d_dendy_zp_rom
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

    JMP LaunchAudio

; --- 常驻 RAM 蹦床 ($0200) ---
trampoline_rom:
.base $0200
PlayOver:
    LDA #$00
    STA $4802
    STA $4801
    JMP ReloadAndPlay
LaunchAudio:
    LDA #$00
    STA DDA_ACC
    STA $14
    STA $4802
    LDA #$01
    STA $11             ; 当前 PRG Bank_Index = 1
    LDA #$02
    STA $4801           ; 必须在 RAM 内切换 32KB 音频 Bank 1
    LDX #$00
    LDY #$00
    JMP $0050
trampoline_end:
.base trampoline_rom + (trampoline_end - PlayOver)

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

 .pad $FFE0, $00
ResetStub:
    SEI
    CLD
    LDA #$00
    STA $4800
    STA $4802
    STA $4801
    JMP $C000

 .pad $FFFA, $EA
    .word ResetStub
    .word ResetStub
    .word ResetStub

 .incbin "temp_prg_audio.bin"
 .incbin "temp_font.chr"
 .incbin "temp_chr_audio.bin"