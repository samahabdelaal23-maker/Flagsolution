/** @odoo-module **/
// Settings page: use The Flag Solutions icons for every app on the left list
import { patch } from "@web/core/utils/patch";
import { SettingsFormCompiler } from "@web/webclient/settings_form_view/settings_form_compiler";

const ICON_DIR = "/flag_theme/static/src/img/apps/";

// Settings app name -> icon file (same set as the app menu icons)
const SETTINGS_ICONS = {
    general_settings: "settings",
    base_setup: "settings",
    account: "accounting",
    sale_management: "sale",
    sale: "sale",
    purchase: "purchase",
    stock: "inventory",
    mrp: "manufacturing",
    hr: "employees",
    hr_attendance: "attendance",
    hr_holidays: "timeoff",
    hr_expense: "expense",
    hr_payroll: "payroll",
    om_hr_payroll: "payroll",
    hr_recruitment: "recruitment",
    hr_timesheet: "timesheet",
    project: "project",
    crm: "crm",
    point_of_sale: "pos",
    website: "website",
    mail: "discuss",
    calendar: "calendar",
    fleet: "fleet",
    maintenance: "maintenance",
    repair: "maintenance",
    survey: "survey",
    mass_mailing: "email",
    im_livechat: "livechat",
    event: "event",
    lunch: "lunch",
    website_slides: "elearning",
    knowledge: "knowledge",
    spreadsheet_dashboard: "dashboards",
    contacts: "contacts",
};

function letterIcon(label) {
    const letter = ((label || "?").trim()[0] || "?").toUpperCase().replace(/[<>&"']/g, "");
    const svg =
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">' +
        '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6E8075"/><stop offset="1" stop-color="#4E5D55"/></linearGradient>' +
        '<linearGradient id="gd" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#F0DFA8"/><stop offset="1" stop-color="#C2A35A"/></linearGradient></defs>' +
        '<rect width="128" height="128" rx="28" fill="url(#bg)"/>' +
        `<text x="64" y="84" text-anchor="middle" font-family="Arial, sans-serif" font-size="54" font-weight="700" fill="url(#gd)">${letter}</text></svg>`;
    return "data:image/svg+xml;base64," + btoa(unescape(encodeURIComponent(svg)));
}

patch(SettingsFormCompiler.prototype, {
    compileApp(el, params) {
        const key = el.getAttribute("name");
        const icon = SETTINGS_ICONS[key];
        el.setAttribute("logo", icon ? `${ICON_DIR}${icon}.svg` : letterIcon(el.getAttribute("string")));
        return super.compileApp(el, params);
    },
});
