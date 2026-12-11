/** @odoo-module **/
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

// Search button in the top bar: opens the quick search (same as Ctrl+K)
export class SawaSearchPill extends Component {
    static template = "sawatech_theme.SearchPill";
    static props = {};

    setup() {
        this.command = useService("command");
    }

    open() {
        this.command.openMainPalette();
    }
}

registry.category("systray").add("sawatech_theme.search_pill", { Component: SawaSearchPill }, { sequence: 1000 });
