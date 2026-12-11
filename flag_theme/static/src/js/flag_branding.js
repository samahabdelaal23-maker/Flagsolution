/** @odoo-module **/
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { WebClient } from "@web/webclient/webclient";
import {
    ErrorDialog,
    ClientErrorDialog,
    NetworkErrorDialog,
    RPCErrorDialog,
    WarningDialog,
    RedirectWarningDialog,
} from "@web/core/errors/error_dialogs";

const stripOdoo = (text) => (text ? String(text).replace(/^Odoo\s+/i, "") : text);

// 1) Browser tab title: "Flag - <page name>" instead of "Odoo"
registry.category("services").add("flag_title", {
    dependencies: ["title"],
    start(env, { title }) {
        title.setParts({ zopenerp: "SawaTech" });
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

// 4) Error / warning dialogs: no "Odoo" in the titles
ErrorDialog.title = _t("Error");
ClientErrorDialog.title = _t("Client Error");
NetworkErrorDialog.title = _t("Network Error");
patch(RPCErrorDialog.prototype, {
    inferTitle() {
        super.inferTitle(...arguments);
        this.title = stripOdoo(this.title);
    },
});
patch(WarningDialog.prototype, {
    inferTitle() {
        return stripOdoo(super.inferTitle(...arguments));
    },
});
patch(RedirectWarningDialog.prototype, {
    setup() {
        super.setup(...arguments);
        this.title = stripOdoo(this.title);
    },
});
