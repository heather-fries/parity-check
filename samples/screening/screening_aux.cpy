S00100*****************************************************************
S00100* SYNTHETIC SCREENING-HISTORY AUX RECORD - DEMONSTRATION ONLY.
S00100* Written for parity-check. Not a CMS copybook. No real data.
S00100* Include with:  COPY SCRNAUX REPLACING ==:PFX:== BY ==SA-==
S00100*                  ==:L1:== BY ==05== ==:L2:== BY ==10==
S00100*                  ==:L3:== BY ==15==.
S00100*****************************************************************
S00100
S00100       :L1:  :PFX:AUX-KEY.
S00100             :L2:  :PFX:BENE-ID       PIC  X(11).
S00100             :L2:  :PFX:HCPCS-CODE    PIC  X(05).
S00100                   88  :PFX:MAMMOGRAPHY
S00100                                        VALUE '77067' '77063'.
S00120                   88  :PFX:COLORECTAL
S00120                                        VALUE 'G0104'
S00120                                         THRU 'G0106'
S00120                                              'G0121' '82270'.
S00100       :L1:  :PFX:RISK-IND          PIC  X(01).
S00100             88  :PFX:RISK-HIGH         VALUE 'H'.
S00100             88  :PFX:RISK-LOW          VALUE 'N'.
S00100             88  :PFX:RISK-NOT-TRACKED  VALUE ' '.
S00100       :L1:  :PFX:SEG-COUNT         PIC S9(03)  COMP-3.
S00100             88  :PFX:MAX-SEGMENTS      VALUE +80.
S00100       :L1:  FILLER                 PIC  X(11).
S00100       :L1:  :PFX:SVC-SEG-TBL
S00100             OCCURS 0 TO 80 TIMES
S00100             DEPENDING ON :PFX:SEG-COUNT
S00100             INDEXED BY :PFX:SEG-IDX.
S00100             :L2:  :PFX:SVC-SEG.
S00100                   :L3:  :PFX:MOD-TYPE       PIC  X(01).
S00100*                  SERVICE DATE IS JULIAN CCYYDDD
S00100                   :L3:  :PFX:SVC-DATE       PIC S9(07)  COMP-3.
S00100                   :L3:  :PFX:CLAIM-TYPE     PIC  X(01).
S00100                   :L3:  :PFX:SERV-TYPE      PIC  X(01).
S00230                   :L3:  :PFX:UNITS          PIC  9(01).
S00310                   :L3:  :PFX:OVERRIDE-IND   PIC  X(01).
S00310                   :L3:  FILLER              PIC  X(01).
S00310*                  :L3:  FILLER              PIC  X(02).
S00230*                  :L3:  FILLER              PIC  X(03).
