app_name = "rx_pharmily"
app_title = "RxPharmily"
app_publisher = "Alexander Appiah"
app_description = "Connect ERPNext to RxPharmily: share prices, answer RxRFQs and MediScope requests"
app_email = "alexanderapps6699@gmail.com"
app_license = "Proprietary"
required_apps = ["frappe", "erpnext"]

# "Get from RxPharmily" on the Quotation and Sales Order lists
app_include_js = ["/assets/rx_pharmily/js/get_from_rxpharmily.js"]
doctype_js = {"Quotation": "public/js/quotation.js"}
doctype_list_js = {
	"Quotation": "public/js/quotation_list.js",
	"Sales Order": "public/js/sales_order_list.js",
}

# Item: "Share with RxPharmily"; links back to RxRFQs on Customer / Quotation / Sales Order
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
	"hourly": ["rx_pharmily.mediscope.refresh_badge"],
	"cron": {"*/5 * * * *": ["rx_pharmily.api.check_request"]},
}

# Rx Home (rx_setup): answer MediScope requests, with a count of those you can fill
rx_home_tiles = [
	{
		"key": "mediscope",
		"order": 126,
		"label": "MediScope requests",
		"section": "Sell",
		"icon": "radar",
		"kind": "route",
		"target": "mediscope",
		"check": "rx_pharmily.mediscope.show_tile",
		"badge": "rx_pharmily.mediscope.badge",
	},
]
