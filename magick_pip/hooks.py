app_name = "magick_pip"
app_title = "Magick PIP"
app_publisher = "Adam Bravia Suksma"
app_description = "Performance Improvement Plan module for ERPNext HR (Frappe v16)"
app_email = "adam@example.com"
app_license = "MIT"

# Employee / Department / Designation live in the HR app
required_apps = ["frappe/hrms"]

# The form script ships inside the doctype folder
# (performance_improvement_plan.js) and is auto-loaded, so no doctype_js needed.
