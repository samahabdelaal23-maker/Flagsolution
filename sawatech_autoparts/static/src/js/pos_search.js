/** @odoo-module */
import { ProductProduct } from "@point_of_sale/app/models/product_product";
import { patch } from "@web/core/utils/patch";

// Let the counter find a part by any of its numbers (OEM or cross references).
patch(ProductProduct.prototype, {
    get searchString() {
        return [super.searchString, this.part_numbers_index || ""].join(" ");
    },
});
