; ==============================================================================
; init.asm - Mapper 342 极速开机蹦床 (带硬件制式自动侦测与闪屏)
; ==============================================================================

.base $C000
RESET:
    SEI
    CLD
    
    ; === 专杀软复位闪烁乱码 ===
    LDA #$00
    STA $2000
    STA $2001
    ; ===================================
    
    LDX #$40
    STX $4017
    LDX #$FF
    TXS

    ; --- PPU 预热 (等待 2 帧) ---
vblank1:
    BIT $2002
    BPL vblank1
vblank2:
    BIT $2002
    BPL vblank2

    ; =========================================================
    ; 硬件制式测速侦测 (NTSC / PAL / Dendy)
    ; =========================================================
vblank3:
    BIT $2002
    BPL vblank3
    
    LDY #$00
    LDX #$00
    .align 16, $EA
@MeasureSpeed:
    INX                 
    BNE @SkipY          
    INY                 
@SkipY:
    BIT $2002           
    BPL @MeasureSpeed   
    
    ; 核心判决阈值
    CPY #$0B
    BCS @SetDendy
    CPY #$0A
    BCS @SetPAL
    
@SetNTSC:
    LDA #$00            ; $00 代表 NTSC
    STA $17             ; 存入零页 $17 备用 (主引擎可用)
    JMP @DoneSpeedTest
    
@SetPAL:
    LDA #$01            ; $01 代表 PAL
    STA $17
    JMP @DoneSpeedTest
    
@SetDendy:
    LDA #$02            ; $02 代表 Dendy
    STA $17
    
@DoneSpeedTest:

    ; =========================================================
    ; 恢复原版蹦床逻辑
    ; =========================================================
    LDX #$FF
    INX
    STX $2000
    STX $2001
    STX $4010

    ; 确保 Bank 00 映射在 $8000 寻址窗口
    LDA #$00
    STA $5000
    STA $5001

    ; 4 字节魔数握手协议
    LDA #$A5
    STA $18
    LDA #$5A
    STA $19
    LDA #$3C
    STA $1A
    LDA #$C3
    STA $1B

    ; 瞬间弹射至 Bank 00 主引擎！
    JMP $8000

NMI:
    INC $1F       ; 与主程序 FRAME_CNT ($1F) 保持一致，避免冲突 $15
    RTI
    
IRQ:
    RTI

    .pad $FFFA
    .word NMI
    .word RESET
    .word IRQ