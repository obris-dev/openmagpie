/** The headings Settings' sidebar lists its areas under, in one place so an
 * area can't start a second "Sending" by a typo. */
export const SETTINGS_GROUP = {
  LLM: "LLM",
  SENDING: "Sending",
} as const;
export type SettingsGroup = (typeof SETTINGS_GROUP)[keyof typeof SETTINGS_GROUP];
