# rx_pharmily

Connects a pharmacy's ERPNext to RxPharmily (Supabase).

- **Link:** RxPharmily Settings › Link signs in once as the facility's dedicated
  connector account. Only the refresh token is kept (encrypted); never the password.
- **Price sync:** the chosen selling price list is pushed with the pharmacy's own
  item codes, a few seconds after a price changes, and in full every night.
  Untick "Share with RxPharmily" on an Item to keep it out.

RxPharmily works without this app; ERPNext keeps working if RxPharmily is down.
