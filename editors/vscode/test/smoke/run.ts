// Starts a real VS Code (downloaded by @vscode/test-electron) with this extension and runs
// ./suite in its extension host. CI runs it under xvfb: `npm run test:smoke`.
// GROKMAP_TEST_REPO is opened as the workspace, so activation (workspaceContains:.git) happens.
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
import { runTests } from "@vscode/test-electron";

async function main(): Promise<void> {
  const extensionDevelopmentPath = path.resolve(__dirname, "../../..");
  const extensionTestsPath = path.resolve(__dirname, "suite");
  const workspace = process.env.GROKMAP_TEST_REPO;
  if (!workspace) throw new Error("set GROKMAP_TEST_REPO to a git repository to open");
  // the suite writes this file as its last step, so a run that never reached it fails here
  const marker = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "grokmap-smoke-")), "done.json");
  await runTests({
    extensionTestsEnv: { GROKMAP_SMOKE_MARKER: marker },
    version: process.env.GROKMAP_VSCODE_VERSION || "stable",
    extensionDevelopmentPath,
    extensionTestsPath,
    launchArgs: [workspace, "--disable-extensions", "--disable-workspace-trust", "--skip-welcome"],
  });
  if (!fs.existsSync(marker)) throw new Error("the smoke suite did not run to the end");
  console.log(`grokmap smoke: ${fs.readFileSync(marker, "utf8")}`);
}

main().catch((err: unknown) => {
  console.error(err);
  process.exit(1);
});
