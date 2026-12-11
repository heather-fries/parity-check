      *****************************************************************
      * SYNTHETIC CLAIM RECORD - FOR DEMONSTRATION ONLY.
      * Not a CMS layout. Contains no real beneficiary or claim data.
      *****************************************************************
       01  CLAIM-REC.
           05  CLM-ID                PIC X(15).
           05  MBI                   PIC X(11).
           05  CLM-TYPE              PIC X(2).
               88  CLM-PART-A        VALUE 'IP' 'OP' 'SN' 'HH'.
               88  CLM-PART-B        VALUE 'PB' 'DM'.
           05  CLM-DATES.
               10  FROM-DT           PIC 9(8).
               10  THRU-DT           PIC 9(8).
           05  PROVIDER-NPI          PIC 9(10).
           05  HCPCS-CD              PIC X(5).
           05  UNITS                 PIC S9(5)     COMP-3.
           05  BILLED-AMT            PIC S9(7)V99  COMP-3.
           05  PAID-AMT              PIC S9(7)V99  COMP-3.
           05  CLM-STATUS            PIC X(1).
           05  DX-CODES              OCCURS 4 TIMES.
               10  DX-CD             PIC X(7).
           05  FILLER                PIC X(10).
