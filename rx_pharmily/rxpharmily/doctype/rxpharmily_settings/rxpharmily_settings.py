import frappe
from frappe.model.document import Document


class RxPharmilySettings(Document):
	def validate(self):
		if self.price_list and not frappe.db.get_value("Price List", self.price_list, "selling"):
			frappe.throw(frappe._("Choose a selling price list."))
