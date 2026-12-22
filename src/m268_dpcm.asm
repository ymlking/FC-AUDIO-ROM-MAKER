.base $E000
CodeStart:

; === 由 Python 脚本动态精准计算注入 ===
TOTAL_BLOCKS = {TOTAL_BLOCKS}
END_BANK_L = {END_BANK_L}
END_BANK_H = {END_BANK_H}
DPCM_RATE = {DPCM_RATE}
; ======================================

CurrentOuterBank = $80
CurrentInnerBank = $81
PlayDmcAddr = $82
GlobalBankL = $83
GlobalBankH = $84

TimerMinutes = $10
TimerSeconds = $11
TimerFrames  = $12
TimerUpdate  = $13
TimerHours   = $14
MinTens      = $15    
MinUnits     = $16    
SecTens      = $17    
SecUnits     = $18    
HrTens       = $19
HrUnits      = $1A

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
    
RamInit:
    LDX #$00
    TXA
ClearRamLoop:
    STA $0000, X
    STA $0100, X
    STA $0300, X
    STA $0400, X
    STA $0500, X
    STA $0600, X
    STA $0700, X
    
    LDA #$FF
    STA $0200, X
    LDA #$00
    INX
    BNE ClearRamLoop

    LDA #$00
    STA $2003
    LDA #$02
    STA $4014

    LDA #$00
    STA $A001
    STA $6000
    STA $6001
    STA $6003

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

    LDA #$00
    STA $2006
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

PaletteClear:
    LDA #$3F
    STA $2006
    LDA #$00
    STA $2006
    LDX #$00
PaletteClearSet:
    LDA PaletteData,X
    STA $2007
    INX
    CPX #$20
    BCC PaletteClearSet
    
    JSR DrawScreenFromBin

PrgInit:
    LDA #$00
    STA CurrentOuterBank
    STA CurrentInnerBank
    STA PlayDmcAddr
    STA GlobalBankL
    STA GlobalBankH
    STA TimerFrames
    STA TimerSeconds
    STA TimerMinutes
    STA TimerHours
    
    LDX CurrentOuterBank
    LDA Table6000, X
    STA $6000
    LDA Table6001, X
    STA $6001

    LDA #$46
    STA $8000
    LDA CurrentInnerBank
    STA $8001

    LDA #$00
    STA $4012
    LDA #$FF
    STA $4013
    
    LDA #DPCM_RATE
    ORA #$80
    STA $4010
    
    LDA #$0F
    STA $4015
    LDA #$1F
    STA $4015
    
    CLI

MainLoop:
    JMP MainLoop

DrawScreenFromBin:
    LDA $2002
    LDA #$20
    STA $2006
    LDA #$00
    STA $2006
    
    LDA #<temp_screen
    STA $00
    LDA #>temp_screen
    STA $01
    LDX #$04
    LDY #$00
DrawScreenLoop:
    LDA ($00), Y
    STA $2007
    INY
    BNE DrawScreenLoop
    INC $01
    DEX
    BNE DrawScreenLoop

    LDA #$00
    STA $2005
    STA $2005
    LDA #$0E
    STA $2001
    LDA #$90
    STA $2000
    RTS

UpdateScreenTime:
    LDA temp_screen+$02CC  
    CMP temp_screen+$02CF  
    BEQ DrawHHMMSS         

DrawMMSS:
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$CA
    STA $2006
    
    LDA MinTens
    JSR GetTopTile
    STA $2007
    LDA MinUnits
    JSR GetTopTile
    STA $2007
    
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$CD
    STA $2006
    
    LDA SecTens
    JSR GetTopTile
    STA $2007
    LDA SecUnits
    JSR GetTopTile
    STA $2007

    LDA $2002
    LDA #$22
    STA $2006
    LDA #$EA
    STA $2006
    
    LDA MinTens
    JSR GetBotTile
    STA $2007
    LDA MinUnits
    JSR GetBotTile
    STA $2007
    
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$ED
    STA $2006
    
    LDA SecTens
    JSR GetBotTile
    STA $2007
    LDA SecUnits
    JSR GetBotTile
    STA $2007
    JMP FinishUpdate

DrawHHMMSS:
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$CA
    STA $2006
    
    LDA HrTens
    JSR GetTopTile
    STA $2007
    LDA HrUnits
    JSR GetTopTile
    STA $2007
    
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$CD
    STA $2006
    
    LDA MinTens
    JSR GetTopTile
    STA $2007
    LDA MinUnits
    JSR GetTopTile
    STA $2007
    
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$D0
    STA $2006
    
    LDA SecTens
    JSR GetTopTile
    STA $2007
    LDA SecUnits
    JSR GetTopTile
    STA $2007

    LDA $2002
    LDA #$22
    STA $2006
    LDA #$EA
    STA $2006
    
    LDA HrTens
    JSR GetBotTile
    STA $2007
    LDA HrUnits
    JSR GetBotTile
    STA $2007
    
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$ED
    STA $2006
    
    LDA MinTens
    JSR GetBotTile
    STA $2007
    LDA MinUnits
    JSR GetBotTile
    STA $2007
    
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$F0
    STA $2006
    
    LDA SecTens
    JSR GetBotTile
    STA $2007
    LDA SecUnits
    JSR GetBotTile
    STA $2007

FinishUpdate:
    LDA #$00
    STA $2005
    STA $2005
    RTS

GetTopTile:
    ASL A          
    CLC
    ADC #$01       
    RTS

GetBotTile:
    ASL A          
    CLC
    ADC #$02       
    RTS

HexToDec:
    LDX #$00       
HexLoop:
    CMP #10
    BCC HexDone
    SBC #10
    INX
    JMP HexLoop
HexDone:
    RTS

IrqProcess:
    PHA
    TXA
    PHA
    TYA
    PHA

    LDA $4015
    
    INC PlayDmcAddr
    LDA PlayDmcAddr
    CMP #$02
    BCC SetupNextPlay
    
    LDA #$00
    STA PlayDmcAddr
    
    INC CurrentInnerBank
    
    INC GlobalBankL
    BNE CheckBankH
    INC GlobalBankH
CheckBankH:
    LDA GlobalBankL
    CMP #END_BANK_L
    BNE CheckInner
    LDA GlobalBankH
    CMP #END_BANK_H
    BNE CheckInner
    
    LDA #$00
    STA CurrentOuterBank
    STA CurrentInnerBank
    STA GlobalBankL
    STA GlobalBankH
    STA PlayDmcAddr
    
    STA TimerFrames
    STA TimerSeconds
    STA TimerMinutes
    STA TimerHours
    LDA #$01
    STA TimerUpdate
    JMP SwitchOuter

CheckInner:
    LDA CurrentInnerBank
    CMP #63
    BNE SetupNextPlay
    
    INC CurrentOuterBank
    LDA #$00
    STA CurrentInnerBank
    
SwitchOuter:
    LDX CurrentOuterBank
    LDA Table6000, X
    STA $6000
    LDA Table6001, X
    STA $6001
    
SetupNextPlay:
    LDA #$46
    STA $8000
    LDA CurrentInnerBank
    STA $8001

    LDA PlayDmcAddr
    CMP #$00
    BNE IsChunk1
    LDA #$00
    BEQ SetAddr
IsChunk1:
    LDA #$40
SetAddr:
    STA $4012
    
    LDA #$FF
    STA $4013

    LDA #DPCM_RATE
    ORA #$80
    STA $4010

    LDA #$1F
    STA $4015

    PLA
    TAY
    PLA
    TAX
    PLA
    RTI

NmiProcess:
    PHA
    TXA
    PHA
    TYA
    PHA

    INC TimerFrames
    LDA TimerFrames
    CMP #60
    BNE CheckUpdatePPU
    LDA #0
    STA TimerFrames

    INC TimerSeconds
    LDA TimerSeconds
    CMP #60
    BNE SetUpdateFlag
    LDA #0
    STA TimerSeconds

    INC TimerMinutes
    LDA TimerMinutes
    CMP #60
    BNE SetUpdateFlag
    LDA #0
    STA TimerMinutes

    INC TimerHours

SetUpdateFlag:
    LDA #1
    STA TimerUpdate

CheckUpdatePPU:
    LDA TimerUpdate
    BEQ EndNMI

    LDA TimerHours
    JSR HexToDec
    STX HrTens
    STA HrUnits

    LDA TimerMinutes
    JSR HexToDec
    STX MinTens
    STA MinUnits
    
    LDA TimerSeconds
    JSR HexToDec
    STX SecTens
    STA SecUnits

    JSR UpdateScreenTime
    LDA #0
    STA TimerUpdate

EndNMI:
    PLA
    TAY
    PLA
    TAX
    PLA
    RTI

Table6000:
    .byte $00, $04, $00, $04, $00, $04, $00, $04
    .byte $00, $04, $00, $04, $00, $04, $00, $04
    .byte $10, $14, $10, $14, $10, $14, $10, $14
    .byte $10, $14, $10, $14, $10, $14, $10, $14
    .byte $20, $24, $20, $24, $20, $24, $20, $24
    .byte $20, $24, $20, $24, $20, $24, $20, $24
    .byte $30, $34, $30, $34, $30, $34, $30, $34
    .byte $30, $34, $30, $34, $30, $34, $30, $34
Table6001:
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

FontData:
    .incbin "temp_font.chr"

temp_screen:
    .incbin "temp_screen.bin"

    .pad $FFFA, $FF
NMI:
    .word NmiProcess
RESET:
    .word ResetProcess
IRQ:
    .word IrqProcess