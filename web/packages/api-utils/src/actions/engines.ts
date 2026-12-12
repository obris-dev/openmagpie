import { EngineListResponseSchema } from "@magpie/schema";

import { http } from "../request";
import { apiRoutes } from "../routes";

/** The server's engines: each one's models, its default and whether it's
 * reachable now (a step's Model choice). */
export const engineActions = {
  list: () => http.get(apiRoutes.engines, EngineListResponseSchema),
};
