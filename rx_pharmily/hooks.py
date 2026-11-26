app_name = "rx_pharmily"
app_title = "RxPharmily"
app_publisher = "Alexander Appiah"
app_description = "Connect ERPNext to RxPharmily: share prices, answer RxRFQs"
app_email = "alexanderapps6699@gmail.com"
app_license = "Proprietary"
required_apps = ["frappe", "erpnext"]

# Item: "Share with RxPharmily"
after_install = "rx_pharmily.install.after_install"
after_migrate = "rx_pharmily.install.after_migrate"

# a price change is pushed a few seconds later, in the background
doc_events = {
	"Item Price": {
		"on_update": "rx_pharmily.sync.on_price_change",
		"on_trash": "rx_pharmily.sync.on_price_change",
	},
	"Item": {"on_update": "rx_pharmily.sync.on_item_change"},
}

# the full list every night: catches anything a single push missed
# while a connection request waits, check RxPharmily for the admin's decision
scheduler_events = {
	"daily_long": ["rx_pharmily.sync.full_sync"],
	"cron": {"*/5 * * * *": ["rx_pharmily.api.check_request"]},
}
