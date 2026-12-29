# Tax notes for Italian residents

Checked in December 2026. Rules change with the budget law: search before relying
on them for a large sale, and suggest an accountant for anything unusual.

- **ETF gains: 26%.** The share of the fund in Italian and white-list government
  bonds is taxed at 12.5%. The script applies 12.5% to the government-bond classes
  and 26% to everything else, so aggregate bond funds, which hold part government
  bonds, are slightly overestimated.
- **ETF losses do not offset ETF gains.** Gains are "redditi di capitale", losses
  are "redditi diversi". The script therefore never nets them.
- **ETF losses can offset** later gains on shares, single bonds, certificates and
  ETCs, within four years. Old losses at the broker ("zainetto fiscale") may lower
  the bill on shares and ETCs: the script doesn't know them, so ask.
- **ETCs (gold, commodities) are not funds**: gains and losses are both "redditi
  diversi" and offset each other. Commodity *ETFs* follow the ETF rule.
- **Regime amministrato**: the broker withholds the tax at each sale, so less cash
  is available for the purchases. **Regime dichiarativo**: it is paid with the tax
  return, so put that money aside.
- **Stamp duty**: 0.20% a year on the value, whichever portfolio is chosen.
- **Tobin tax**: only on purchases of large Italian shares, not on ETFs. The 2027
  budget bill doubles it from 0.2% to 0.4% on regulated markets; it was still
  before parliament when this was written.

Sources: justetf.com/it (ETF and ETC taxation), investitorecomune.it and
milanofinanza.it (2027 budget bill).
