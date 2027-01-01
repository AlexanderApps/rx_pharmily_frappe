app_name = "rx_pharmily"
app_title = "RxPharmily"
app_publisher = "Alexander Appiah"
app_description = "Connect ERPNext to RxPharmily: share prices, answer RxRFQs and MediScope requests"
app_email = "alexanderapps6699@gmail.com"
app_license = "Proprietary"
required_apps = ["frappe", "erpnext"]

# "Get from RxPharmily" on the Quotation and Sales Order lists
app_include_js = ["/assets/rx_pharmily/js/rx_loader.js", "/assets/rx_pharmily/js/rx_photo.js", "/assets/rx_pharmily/js/get_from_rxpharmily.js", "/assets/rx_pharmily/js/mediscope_ask.js"]
doctype_js = {
	"Quotation": "public/js/quotation.js",
	# Ask on MediScope (rx_stock's Pings and Customer Requests)
	"Rx Ping": "public/js/rx_ping.js",
	"Rx Customer Request": "public/js/rx_customer_request.js",
	# Send to RxPharmily (rfq_send)
	"Request for Quotation": "public/js/request_for_quotation.js",
}
doctype_list_js = {
	"Quotation": "public/js/quotation_list.js",
	"Sales Order": "public/js/sales_order_list.js",
}

# Item: "Share with RxPharmily"; links back to RxRFQs on Customer / Quotation / Sales Order
after_install = "rx_pharmily.install.after_install"
boot_session = "rx_pharmily.mediscope_ask.boot_session"
after_migrate = "rx_pharmily.install.after_migrate"

# a price change is pushed a few seconds later, in the background
doc_events = {
	# Rx Setup Settings → Features: the desk's RxPharmily fields follow the switch
	"Rx Setup Settings": {"on_update": "rx_pharmily.install.on_settings_saved"},
	"Item Price": {
		"on_update": "rx_pharmily.sync.on_price_change",
		"on_trash": "rx_pharmily.sync.on_price_change",
	},
	"Item": {"on_update": "rx_pharmily.sync.on_item_change"},
	# the placeholder "RxPharmily" supplier on an RFQ never gets an email
	"Request for Quotation": {"validate": "rx_pharmily.rfq_send.on_rfq_validate"},
}

# the full list every night: catches anything a single push missed
# while a connection request waits, check RxPharmily for the admin's decision
scheduler_events = {
	"daily_long": ["rx_pharmily.sync.full_sync"],
	"hourly": ["rx_pharmily.mediscope.refresh_badge", "rx_pharmily.mediscope_ask.poll", "rx_pharmily.rfq_responses.poll"],
	"cron": {"*/5 * * * *": ["rx_pharmily.api.check_request"]},
}

# RxPharmily on the POS Next screen: sidebar button + panel (rx_setup loads it unless
# Rx Setup Settings → POS Screen → RxPharmily on the POS is off)
rx_pos_include_js = ["/assets/rx_pharmily/js/rx_loader.js", "/assets/rx_pharmily/js/rx_photo.js", "/assets/rx_pharmily/js/rxpharmily_pos.js"]

# Rx Home (rx_setup): MediScope requests you can fill, and answers to the ones you asked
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
	{
		"key": "mediscope_asks",
		"order": 127,
		"label": "Asked on MediScope",
		"section": "Sell",
		"icon": "message-circle-question-mark",
		"kind": "list",
		"target": "RxPharmily MediScope Request",
		"check": "rx_pharmily.mediscope_ask.show_tile",
		"badge": "rx_pharmily.mediscope_ask.badge",
	},
]

# Rx Home dashboard cards (rx_setup.home.dashboard): what they show and who sees which scope
rx_home_widgets = ["rx_pharmily.mediscope_ask.widgets"]
