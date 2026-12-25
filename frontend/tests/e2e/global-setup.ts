import { rmSync } from "node:fs";
import { e2eEnv } from "../../playwright.config";
import { dbTool } from "./helpers";

export default function globalSetup() {
  rmSync(e2eEnv.EMAIL_OUTBOX_PATH, { force: true });
  // Only data is cleared: the backend has already created its indexes, so keep the collections.
  dbTool("reset-data");
}
