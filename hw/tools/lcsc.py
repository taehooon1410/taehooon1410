"""LCSC part numbers (JLCPCB parts library), checked on jlcpcb.com/partdetail
pages 2026-11-29.  B = Basic, E = Extended (extended parts add a JLC setup fee).
"""
LCSC = {
    # resistors 0603 / 0805
    '5.1k': 'C23186',      # B
    '2.4k': 'C22940',      # B
    '1k': 'C21190',        # B
    '100R': 'C22775',      # B
    '100k': 'C25803',      # B
    '10k': 'C25804',       # B
    '4.7k': 'C23162',      # B
    '470k': 'C23178',      # B
    '49.9R': 'C23185',     # B
    '12.4k': 'C22865',     # E
    '22R0805': 'C17561',   # B
    '47R0805': 'C17714',   # B
    # capacitors
    '100nF': 'C14663',     # B 0603 X7R 50V
    '1uF': 'C15849',       # B 0603
    '4.7uF': 'C19666',     # B 0603
    '2.2nF': 'C1604',      # B 0603
    '10nF': 'C57112',      # B 0603
    '18pF': 'C1647',       # B 0603 C0G
    '10uF': 'C15850',      # B 0805 25V
    '22uF': 'C45783',      # B 0805 25V
    '4.7nF100V': 'C513576',  # E 0805 C0G 100V
    # semiconductors
    'TP4056': 'C16581',    # E
    'DW01A': 'C351410',    # E
    'FS8205A': 'C14212',   # E (TSSOP-8)
    'AO3401A': 'C15127',   # B
    'SS14': 'C2480',       # B
    'AP2112K-3.3': 'C51118',  # E
    'USBLC6-2SC6': 'C7519',   # E
    'S8050': 'C2146',      # B
    'S8550': 'C8542',      # B (SS8550)
    '2N7002': 'C8545',     # B
    '1N4148W': 'C81598',   # B
    'BAT54S': 'C2961215',  # E
    'SMF5.0A': 'C1509112',  # E
    'MCP6002': 'C7377',    # E
    'WS2812B-2020': 'C965555',  # E
    'LED_RED': 'C2286',    # B
    'LED_GREEN': 'C12624',  # E
    'W5500': 'C32843',     # E
    'ME6211C33': 'C82942',  # E
    'AT24C02': 'C6203',    # E
    'XTAL25M': 'C9006',    # B (CL 12 pF -> load caps 18 pF, see report)
    'HX1198NL': 'C5739858',  # E (HX1198FNL itself is not stocked)
    # electromechanical (hand-soldered, numbers given for ordering)
    'TYPE-C-31-M-12': 'C165948',
    'ESP32-S3-WROOM-1-N16R8': 'C2913202',
    '104031-0811': 'C585350',
    'S2B-PH-SM4-TB': 'C295747',
    'MSK12C02': 'C431540',
    'TL3342': 'C2886898',
    'PTS810': '',
    'CMT-8504': 'C22359707',
    'RJ45-54602-908': 'C2847314',
}
