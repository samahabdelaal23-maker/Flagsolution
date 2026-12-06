/** @odoo-module **/
import { registry } from "@web/core/registry";

// 1) Browser tab title: "Flag - <page name>" instead of "Odoo"
registry.category("services").add("flag_title", {
    dependencies: ["title"],
    start(env, { title }) {
        title.setParts({ zopenerp: "Flag" });
    },
});

// 2) Remove Odoo links from the user menu (top-right avatar)
const userMenu = registry.category("user_menuitems");
for (const key of ["documentation", "support", "odoo_account"]) {
    if (userMenu.contains(key)) {
        userMenu.remove(key);
    }
}
