// Runs inside VS Code's extension host (see ./run). Checks the packaged extension activates in a
// git repository and registers every command it declares.
import assert from "node:assert/strict";
import * as fs from "node:fs";
import * as vscode from "vscode";

export async function run(): Promise<void> {
  const ext = vscode.extensions.getExtension("aadithya-kl.grokmap");
  assert.ok(ext, "the extension is installed in the test instance");
  await ext.activate();
  assert.equal(ext.isActive, true);

  const declared: string[] = ext.packageJSON.contributes.commands.map((c: { command: string }) => c.command);
  const registered = new Set(await vscode.commands.getCommands(true));
  const missing = declared.filter((c) => !registered.has(c));
  assert.deepEqual(missing, [], "every command in package.json is registered");

  // a command that only reads: it must not throw with the demo repository open
  await vscode.commands.executeCommand("grokmap.refresh");
  const marker = process.env.GROKMAP_SMOKE_MARKER;
  if (marker) fs.writeFileSync(marker, JSON.stringify({ active: ext.isActive, commands: declared.length }));
}
