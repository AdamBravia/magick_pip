// Auto-loaded form script for Performance Improvement Plan.

frappe.ui.form.on("Performance Improvement Plan", {
  refresh(frm) {
    if (frm.is_new() || frm.doc.docstatus === 2) return;

    // Only surface the Google Meet button when integration is turned on.
    frappe.db
      .get_single_value("PIP Settings", "enable_google_integration")
      .then((enabled) => {
        if (!enabled) return;

        frm.add_custom_button(
          __("Schedule PIP Review (Google Meet)"),
          () => {
            const d = new frappe.ui.Dialog({
              title: __("Schedule PIP Review"),
              fields: [
                { fieldname: "start", label: __("Start"), fieldtype: "Datetime", reqd: 1 },
                { fieldname: "duration", label: __("Duration (minutes)"), fieldtype: "Int", default: 45 },
                {
                  fieldname: "meeting_type",
                  label: __("Type"),
                  fieldtype: "Select",
                  options: ["Review", "30-Day", "60-Day", "90-Day", "Weekly 1:1", "Final"].join("\n"),
                  default: "Review",
                },
              ],
              primary_action_label: __("Create"),
              primary_action(values) {
                frm
                  .call("schedule_review_meeting", {
                    start_datetime: values.start,
                    duration_minutes: values.duration,
                    meeting_type: values.meeting_type,
                  })
                  .then(() => {
                    d.hide();
                    setTimeout(() => frm.reload_doc(), 2500);
                  });
              },
            });
            d.show();
          },
          __("Actions")
        );
      });
  },
});
