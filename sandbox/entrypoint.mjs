// Makes the credential proxy's unix socket reachable at 127.0.0.1:8080, then runs the agent.
// The container has no other network, so this is the agent's only way out.
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import net from "node:net";

// The overrides exist for tests that run this file outside a container.
const SOCKET = process.env.ENTRYPOINT_SOCKET ?? "/run/facilitator/proxy.sock";
const PORT = Number(process.env.ENTRYPOINT_PORT ?? 8080);
const [command, ...args] = process.argv.slice(2);
if (!command) {
  console.error("usage: entrypoint.mjs COMMAND [ARGS...]");
  process.exit(64);
}

if (existsSync(SOCKET)) {
  const server = net.createServer((client) => {
    const proxy = net.connect(SOCKET);
    client.pipe(proxy).pipe(client);
    client.on("error", () => proxy.destroy());
    proxy.on("error", () => client.destroy());
  });
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(PORT, "127.0.0.1", resolve);
  });
}

const child = spawn(command, args, { stdio: "inherit" });
for (const signal of ["SIGTERM", "SIGINT", "SIGHUP"]) {
  process.on(signal, () => child.kill(signal));
}
child.on("error", (error) => {
  console.error(`could not run ${command}: ${error.message}`);
  process.exit(127);
});
child.on("exit", (code, signal) => process.exit(signal ? 1 : code));
