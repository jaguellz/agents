import { readFile, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { createServer } from "node:net";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const [modulePath, directory] = process.argv.slice(2);
const { UmpServer, JsonFileStore, JsonlAuditLog, createMcpServer, generateKeyPair } =
  await import(pathToFileURL(modulePath));
const requireFromUmp = createRequire(modulePath);
const transportPath = requireFromUmp.resolve("@modelcontextprotocol/sdk/server/stdio.js");
const { StdioServerTransport } = await import(pathToFileURL(transportPath));

process.umask(0o077);

async function loadKey(path) {
  try {
    const { seed } = JSON.parse(await readFile(path, "utf8"));
    return generateKeyPair(Buffer.from(seed, "base64"));
  } catch (error) {
    if (error.code !== "ENOENT") throw error;
    const key = generateKeyPair();
    const seed = Buffer.from(key.privateKey).toString("base64");
    await writeFile(path, JSON.stringify({ seed }), { flag: "wx", mode: 0o600 });
    return key;
  }
}

const key = await loadKey(join(directory, "key.json"));
const store = await JsonFileStore.open(join(directory, "memory.ump.json"));
const audit = await JsonlAuditLog.open(join(directory, "audit.log.jsonl"), { key });
const ump = new UmpServer({ name: "ump-memory", conformance: "L2", store, key, audit });

const server = createServer((socket) => {
  const session = createMcpServer(ump, { owner: key.did });
  socket.on("error", () => socket.destroy());
  socket.on("close", () => void session.close());
  session.connect(new StdioServerTransport(socket, socket)).catch(() => socket.destroy());
});
server.listen(join(directory, "mcp.sock"), () => process.stdout.write("ready\n"));
