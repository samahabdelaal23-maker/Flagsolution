/** @odoo-module **/
// Show "/<database name>/..." (e.g. /FlagBPO/inventory) in the address bar instead of "/odoo/..."
import { router, startRouter } from "@web/core/browser/router";
import { session } from "@web/session";

const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const PREFIX = session.db || "odoo";
const OLD_PREFIXES = ["the-flag-solutions"];
const ourPrefix = new RegExp(`^/(${[PREFIX, ...OLD_PREFIXES].map(escapeRe).join("|")})(?=/|$)`);
const odooPrefix = /^\/odoo(?=\/|\?|$)/;

const originalStateToUrl = router.stateToUrl;
const originalUrlToState = router.urlToState;

router.stateToUrl = (state) =>
    originalStateToUrl(state).replace(odooPrefix, `/${encodeURIComponent(PREFIX)}`);

router.urlToState = (urlObj) => {
    if (PREFIX !== "odoo" && ourPrefix.test(urlObj.pathname)) {
        const url = new URL(urlObj.href);
        url.pathname = urlObj.pathname.replace(ourPrefix, "/odoo");
        return originalUrlToState(url);
    }
    return originalUrlToState(urlObj);
};

// Read the current address again with the new rules
startRouter();
