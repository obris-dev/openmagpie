import { EngineListResponseSchema } from "@magpie/schema";

import { http } from "../request";
import { apiRoutes } from "../routes";

/** The account's LLM connections, the default first: each one's models, its
 * default model and whether it's reachable, as the server last checked them
 * (a step's Model choice). */
export const engineActions = {
  list: () => http.get(apiRoutes.engines, EngineListResponseSchema),
};
