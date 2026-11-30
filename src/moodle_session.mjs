// Prints "Name=value" of the MoodleSession cookie that moodle-cli cached (for downloading
// Moodle-hosted images such as pluginfile.php attachments). Used only by monitor.py on this
// server; never logged. Mirrors moodle-cli's own cache format (AES-GCM, key = SHA-256 of the
// secret stored through secret-tool).
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { createHash, webcrypto } from "node:crypto";
import { homedir } from "node:os";
import { join } from "node:path";

const home = homedir();
const profile = "local-cache-" + createHash("sha256").update(home).digest("hex").slice(0, 16);
const record = JSON.parse(execFileSync("secret-tool", ["lookup", "service", "moodle-cli-mcp", "profile", profile]).toString());
const file = JSON.parse(readFileSync(join(home, ".cache/moodle-cli/session.json"), "utf8"));
const envelope = JSON.parse(file.encrypted_session);
const b64 = (s) => Buffer.from(s.replaceAll("-", "+").replaceAll("_", "/"), "base64");
const raw = createHash("sha256").update(record.sessionEncryptionKey).digest();
const key = await webcrypto.subtle.importKey("raw", raw, { name: "AES-GCM" }, false, ["decrypt"]);
const plain = await webcrypto.subtle.decrypt({ name: "AES-GCM", iv: b64(envelope.iv) }, key, b64(envelope.ciphertext));
const session = JSON.parse(new TextDecoder().decode(plain));
process.stdout.write(`${session.cookieName}=${session.cookieValue}`);
