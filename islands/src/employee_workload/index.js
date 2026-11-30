import { mountVueIsland } from "@framework/ui/island";
import Root from "./Root.vue";
export const mount = (el, context) => mountVueIsland(el, { ...context, component: Root });
