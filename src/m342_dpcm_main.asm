.include "config.asm"
    .base $E000

Reset:
    SEI
    CLD
    LDX #$FF
    TXS
    LDA #$40
    STA $4017
    LDX #0
    STX $2000
    STX $2001
    STX $4010

    TXA
clear_ram:
    STA $0000, X
    STA $0100, X
    STA $0400, X
    STA $0500, X
    STA $0600, X
    STA $0700, X
    
    LDA #$FF
    STA $0200, X
    LDA #$00
    INX
    BNE clear_ram

    LDA #$40
    STA $4011

    STX $06
    STX $07
    STX $08
    STX $09
    STX $0A
    STX $0B
    STX $0C
    STX $0D
    STX $0E
    STX $0F

    LDX #0
CopyTramp:
    LDA TrampData, X
    STA $0300, X
    INX
    CPX #(TrampEnd - TrampData)
    BNE CopyTramp

WaitV1:
    BIT $2002
    BPL WaitV1
WaitV2:
    BIT $2002
    BPL WaitV2

    LDA #$80
    STA $A001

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

    LDA #$00
    STA $2003
    LDA #$02
    STA $4014

    LDA $2002
    LDA #$00
    STA $2006
    STA $2006
    LDA #<font_data
    STA $10             
    LDA #>font_data
    STA $11             
    LDX #$10            
    LDY #$00
copy_chr:
    LDA ($10), Y
    STA $2007
    INY
    BNE copy_chr
    INC $11
    DEX
    BNE copy_chr

    LDA $2002
    LDA #$3F
    STA $2006
    LDA #$00
    STA $2006
    LDX #$00
load_palette:
    LDA palette_data, X
    STA $2007
    INX
    CPX #$20
    BNE load_palette

    JSR DrawScreenFromBin

    LDA #0
    STA $00         
    STA $01         
    LDA #$46
    STA $8000
    LDA $00
    STA $8001
    LDA #0
    STA $4012
    LDA #$FF
    STA $4013
    
    LDA #DPCM_RATE
    ORA #$80
    STA $4010
    
    LDA #$1F
    STA $4015
    CLI
IdleLoop:
    JMP IdleLoop    

DrawScreenFromBin:
    LDA $2002
    LDA #$20
    STA $2006
    LDA #$00
    STA $2006
    
    LDA #<temp_screen
    STA $10
    LDA #>temp_screen
    STA $11
    LDX #$04
    LDY #$00
DrawScreenLoop:
    LDA ($10), Y
    STA $2007
    INY
    BNE DrawScreenLoop
    INC $11
    DEX
    BNE DrawScreenLoop

    LDA #$80            
    STA $2000           
    LDA $2002
    LDA #$00
    STA $2005
    STA $2005
    LDA #%00001010      
    STA $2001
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
    
    LDA $0A
    JSR GetTopTile
    STA $2007
    LDA $09
    JSR GetTopTile
    STA $2007
    
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$CD
    STA $2006
    
    LDA $08
    JSR GetTopTile
    STA $2007
    LDA $07
    JSR GetTopTile
    STA $2007

    LDA $2002
    LDA #$22
    STA $2006
    LDA #$EA
    STA $2006
    
    LDA $0A
    JSR GetBotTile
    STA $2007
    LDA $09
    JSR GetBotTile
    STA $2007
    
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$ED
    STA $2006
    
    LDA $08
    JSR GetBotTile
    STA $2007
    LDA $07
    JSR GetBotTile
    STA $2007
    JMP FinishUpdate

DrawHHMMSS:
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$CA
    STA $2006
    
    LDA $0C
    JSR GetTopTile
    STA $2007
    LDA $0B
    JSR GetTopTile
    STA $2007
    
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$CD
    STA $2006
    
    LDA $0A
    JSR GetTopTile
    STA $2007
    LDA $09
    JSR GetTopTile
    STA $2007
    
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$D0
    STA $2006
    
    LDA $08
    JSR GetTopTile
    STA $2007
    LDA $07
    JSR GetTopTile
    STA $2007

    LDA $2002
    LDA #$22
    STA $2006
    LDA #$EA
    STA $2006
    
    LDA $0C
    JSR GetBotTile
    STA $2007
    LDA $0B
    JSR GetBotTile
    STA $2007
    
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$ED
    STA $2006
    
    LDA $0A
    JSR GetBotTile
    STA $2007
    LDA $09
    JSR GetBotTile
    STA $2007
    
    LDA $2002
    LDA #$22
    STA $2006
    LDA #$F0
    STA $2006
    
    LDA $08
    JSR GetBotTile
    STA $2007
    LDA $07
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

AudioIRQ:
    PHA
    TXA
    PHA
    TYA
    PHA
    
    LDA $4015
    AND #$80
    BEQ NotDPCM
    
    INC $01
    LDA $01
    CMP #2
    BCC NextBlock
    
    LDA #0
    STA $01
    INC $00

    LDA $02
    CMP #END_SUPERBANK
    BNE @CheckCross
    LDA $00
    CMP #END_SUBBANK
    BEQ ForceLoop
    
@CheckCross:
    LDA $00
    CMP #62         
    BCC NextBlock

CrossBank:
    JMP $0300

ForceLoop:
    JMP $0300 + (TrampLoopBack - TrampData)

NextBlock:
    LDA #$46
    STA $8000
    LDA $00
    STA $8001
    
    LDA $01
    BEQ @NormalC
    LDA #$40
    BNE @NormalS
@NormalC:
    LDA #0
@NormalS:
    STA $4012
    LDA #$FF
    STA $4013
    
    LDA #DPCM_RATE
    ORA #$80
    STA $4010
    
    LDA #$1F
    STA $4015

NotDPCM:
    PLA
    TAY
    PLA
    TAX
    PLA
    RTI

ReturnFromTramp:
    LDA #$46
    STA $8000
    LDA $00
    STA $8001
    
    LDA $01
    BEQ @TrampC
    LDA #$40
    BNE @TrampS
@TrampC:
    LDA #0
@TrampS:
    STA $4012
    LDA #$FF
    STA $4013
    
    LDA #DPCM_RATE
    ORA #$80
    STA $4010
    
    LDA #$1F
    STA $4015

    INC $0F         
    LDA $0E
@WaitVblank:
    CMP $0E         
    BEQ @WaitVblank

    LDA #$00
    STA $2001       
    
    LDA #$80
    STA $2000       
    LDA $2002       
    LDA #$00
    STA $2005       
    STA $2005       
    
    LDA #%00001010  
    STA $2001       
    
    DEC $0F         
    JMP NotDPCM     

TrampData:
    LDA #0
    STA $00         
    STA $01         

    INC $02         
    LDA $02
    CMP #TOTAL_SUPERBANKS
    BCC TrampForward        
    
TrampLoopBack:
    LDA #0
    STA $02
    STA $00
    STA $01
    LDA #$20
    STA $04
    LDA #$00
    STA $05
    STA $06
    STA $07
    STA $08
    STA $09
    STA $0A
    STA $0B
    STA $0C
    INC $0D
    JMP TrampApply
    
TrampForward:
    LDA $04
    CLC
    ADC #$20
    STA $04
    LDA $05
    ADC #0          
    STA $05
    
TrampApply:
    LDA $05
    STA $5000       
    LDA $04
    STA $5001
    LDA #$E0
    STA $5002
    LDA #$80
    STA $5003
    LDA #$00
    STA $5004
    STA $5005
    LDA #$14
    STA $5006
    LDA #$0B        
    STA $5007
    JMP ReturnFromTramp
TrampEnd:

NMI:
    PHA
    TXA
    PHA
    TYA
    PHA

    INC $0E         

    INC $06
    LDA $06
    CMP #60
    BNE @CheckUpdate
    LDA #0
    STA $06

    INC $0D         

    INC $07         
    LDA $07
    CMP #10
    BNE @CheckUpdate
    LDA #0
    STA $07

    INC $08         
    LDA $08
    CMP #6
    BNE @CheckUpdate
    LDA #0
    STA $08

    INC $09         
    LDA $09
    CMP #10
    BNE @CheckUpdate
    LDA #0
    STA $09

    INC $0A         
    LDA $0A
    CMP #6
    BNE @CheckUpdate
    LDA #0
    STA $0A

    INC $0B         
    LDA $0B
    CMP #10
    BNE @CheckUpdate
    LDA #0
    STA $0B
    
    INC $0C         

@CheckUpdate:
    LDA $0F         
    BEQ @LockSafe
    JMP @EndNMI     
@LockSafe:
    LDA $0D         
    BNE @DoDraw
    JMP @EndNMI

@DoDraw:
    LDA #0
    STA $0D

    JSR UpdateScreenTime

@EndNMI:
    PLA
    TAY
    PLA
    TAX
    PLA
    RTI

palette_data:
    .byte $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30
    .byte $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30, $11,$30,$30,$30

temp_screen:
    .incbin "temp_screen.bin"

font_data:
    .incbin "temp_font.chr", 0, 4096

    .pad $FFFA, $FF
    .dw NMI, Reset, AudioIRQ