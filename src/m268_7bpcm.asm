; ==============================================================================
; m268_7bpcm.asm - Mapper 268 单曲 7-bit PCM (0爆音零页热核 + 跨页流水线)
; ==============================================================================

.base $E000
CodeStart:

END_OUTER = {END_OUTER}
END_INNER = {END_INNER}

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
    STA $4015

    ; 上电稳定延时
    LDA #$03
    STA $00
PowerStabilizeOuter:
    LDY #$00
PowerStabilizeMiddle:
    LDX #$00
PowerStabilizeInner:
    DEX
    BNE PowerStabilizeInner
    DEY
    BNE PowerStabilizeMiddle
    DEC $00
    BNE PowerStabilizeOuter

    LDA #$40
    STA $4017
    STA $4011

    LDA #$00
    STA $2000
    STA $2001

WaitVblank1:
    BIT $2002
    BPL WaitVblank1
WaitVblank2:
    BIT $2002
    BPL WaitVblank2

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
    LDA #$00
    STA DDA_ACC

    ; 初始化内层 MMC3 与外层映射
    LDA #$00
    STA $A001
    STA $6000
    STA $6001
    STA $6003
    LDA #$01
    STA $A000

    LDA #$00
    STA $8000
    STA $8001
    LDA #$01
    STA $8000
    LDA #$02
    STA $8001
    LDA #$02
    STA $8000
    LDA #$04
    STA $8001
    LDA #$03
    STA $8000
    LDA #$05
    STA $8001
    LDA #$04
    STA $8000
    LDA #$06
    STA $8001
    LDA #$05
    STA $8000
    LDA #$07
    STA $8001

    LDX #$00
MapperLockDelay:
    DEX
    BNE MapperLockDelay

    ; 闪屏反馈制式颜色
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

    ; 复制 4KB 字模至 CHR-RAM ($1000)
    LDA #$10
    STA $2006
    LDA #$00
    STA $2006
    LDA #<FontData
    STA $00
    LDA #>FontData
    STA $01
    LDX #16
    LDY #0
CopyCHR:
    LDA ($00), Y
    STA $2007
    INY
    BNE CopyCHR
    INC $01
    DEX
    BNE CopyCHR

    ; 清屏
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

    ; 加载调色板
    LDA #$3F
    STA $2006
    LDA #$00
    STA $2006
    LDX #0
PalLoop:
    LDA PaletteData, X
    STA $2007
    INX
    CPX #32
    BNE PalLoop

    ; 推送 UI 画面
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

WaitVblankUI:
    BIT $2002
    BPL WaitVblankUI
    LDA #$00
    STA $2005
    STA $2005
    LDA #$0E
    STA $2001
    LDA #$10
    STA $2000

; --- 启动播放 / 循环回绕入口 (装填零页热核 + 跨页流水线并复位外层 0 / 内层 0) ---
PlayOver:
    LDA #$00
    STA $10             ; DDA_ACC
    STA $11             ; Inner Bank = 0
    STA $12             ; Outer Block = 0
    STA $13
    STA $6000
    STA $6000
    STA $6001
    STA $6001
    LDA #$06
    STA $8000
    LDA #$00
    STA $8001

    LDA REGION_FLAG
    CMP #$01
    BEQ @load_pal
    CMP #$02
    BEQ @load_dendy
@load_ntsc:
    LDA #<m268_ntsc_zp_rom
    STA $00
    LDA #>m268_ntsc_zp_rom
    STA $01
    JMP @do_copy
@load_pal:
    LDA #<m268_pal_zp_rom
    STA $00
    LDA #>m268_pal_zp_rom
    STA $01
    JMP @do_copy
@load_dendy:
    LDA #<m268_dendy_zp_rom
    STA $00
    LDA #>m268_dendy_zp_rom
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

    LDY #$00
    JMP $0050

; --- Python 注入三制式零页热核 + 跨页流水线 ---
{SINGLE_PCM_ENGINES}

; --- Mapper 268 外层寻址表 (常驻 $E000 固定银行，零 RAM 占用) ---
Table6000_ROM:
    .byte $00, $04, $00, $04, $00, $04, $00, $04
    .byte $00, $04, $00, $04, $00, $04, $00, $04
    .byte $10, $14, $10, $14, $10, $14, $10, $14
    .byte $10, $14, $10, $14, $10, $14, $10, $14
    .byte $20, $24, $20, $24, $20, $24, $20, $24
    .byte $20, $24, $20, $24, $20, $24, $20, $24
    .byte $30, $34, $30, $34, $30, $34, $30, $34
    .byte $30, $34, $30, $34, $30, $34, $30, $34

Table6001_ROM:
    .byte $00, $00, $10, $10, $04, $04, $14, $14
    .byte $08, $08, $18, $18, $0C, $0C, $1C, $1C
    .byte $00, $00, $10, $10, $04, $04, $14, $14
    .byte $08, $08, $18, $18, $0C, $0C, $1C, $1C
    .byte $00, $00, $10, $10, $04, $04, $14, $14
    .byte $08, $08, $18, $18, $0C, $0C, $1C, $1C
    .byte $00, $00, $10, $10, $04, $04, $14, $14
    .byte $08, $08, $18, $18, $0C, $0C, $1C, $1C

PaletteData:
    .byte $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30
    .byte $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30

ScreenData:
    .incbin "temp_screen.bin"

FontData:
    .incbin "temp_font.chr"

NmiProcess:
    RTI

    .pad $FFFA, $FF
    .word NmiProcess
    .word ResetProcess
    .word NmiProcess