/** @odoo-module **/
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";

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

// 3) After login, open the Flag home screen instead of the first app
patch(WebClient.prototype, {
    _loadDefaultApp() {
        return this.actionService.doAction("flag_home", { clearBreadcrumbs: true });
    },
});
