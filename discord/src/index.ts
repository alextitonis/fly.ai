// fly.ai Discord bot: logs in over the gateway, answers ! commands and talks back like a fly when tagged. No HTTP server, so no ports on fly.io.
// Reading messages needs the Message Content intent: developer portal -> Bot -> Privileged Gateway Intents.
import { Client, Events, GatewayIntentBits, type Message } from "discord.js";
import { commands, PREFIX } from "./commands/index.ts";
import { need } from "./env.ts";
import { flyReply } from "./fly.ts";
import { intentOf } from "./intent.ts";
import { parseTargets, startAlpha } from "./alpha.ts";
import { startScout } from "./scout.ts";
import { startResearchJobs } from "./researchjobs.ts";

const byName = new Map(commands.flatMap((c) => [c.name, ...(c.aliases ?? [])].map((n) => [n, c] as const)));
const guildIds = new Set((process.env.DISCORD_GUILD_ID ?? "").split(",").map((x) => x.trim()).filter(Boolean)); // only these servers, when set
const client = new Client({
  intents: [GatewayIntentBits.Guilds, GatewayIntentBits.GuildMessages, GatewayIntentBits.MessageContent],
});

client.once(Events.ClientReady, (c) => {
  console.log(`logged in as ${c.user.tag} in ${c.guilds.cache.size} server(s)`);
  // the alpha feed (src/alpha.ts): our channel (ALPHA_CHANNEL_ID) and partners' (ALPHA_PARTNERS, "channel:role,...")
  const alpha = parseTargets(process.env.ALPHA_CHANNEL_ID, process.env.ALPHA_PARTNERS);
  if (alpha.length) startAlpha(c, alpha, { flies: Number(process.env.ALPHA_FLIES ?? 5), pollMs: Number(process.env.ALPHA_POLL_MS ?? 120_000) });
  startResearchJobs();   // partner apps' research (src/researchjobs.ts): on with RESEARCH_WORKER_TOKEN
  startScout();   // the research scout (src/scout.ts): on with DESK_RESEARCH_TOKEN, sends verdicts to the desk, posts nothing
});

/** "fly.ai is typing…" for as long as `work` runs (Discord's lasts 10 s, a command can take a minute): it isn't stuck. */
async function whileTyping(message: Message<true>, work: () => Promise<void>): Promise<void> {
  const type = () => { if ("sendTyping" in message.channel) void message.channel.sendTyping().catch(() => {}); };
  type();
  const timer = setInterval(type, 8_000);
  try {
    await work();
  } finally {
    clearInterval(timer);
  }
}

// tagging the bot (or replying to it) gets a fly line back, at most one per person every TAG_COOLDOWN_MS
const TAG_COOLDOWN_MS = 5_000;
const lastTag = new Map<string, number>();

client.on(Events.MessageCreate, async (message) => {
  if (message.author.bot || !message.inGuild()) return;
  if (guildIds.size && !guildIds.has(message.guildId)) return;
  if (!message.content.startsWith(PREFIX)) {
    if (!message.mentions.users.has(client.user!.id)) return;
    const now = Date.now();
    if (now - (lastTag.get(message.author.id) ?? 0) < TAG_COOLDOWN_MS) return;
    lastTag.set(message.author.id, now);
    const text = message.content.replace(/<@!?\d+>/g, " ");
    // a question a command can answer ("how's the price") gets that command's answer; anything else, a fly line
    const intent = intentOf(text);
    const asked = intent && byName.get(intent.command);
    if (asked) {
      try {
        await whileTyping(message, () => asked.run(message, intent.args));
      } catch (err) {
        console.error(`tag -> ${intent.command} failed`, err);
        await message.reply("Couldn't get that right now, try again in a minute.").catch(() => {});
      }
      return;
    }
    await message.reply({ content: flyReply(text, message.channelId), allowedMentions: { repliedUser: false } }).catch(() => {});
    return;
  }
  const [name = "", ...args] = message.content.slice(PREFIX.length).trim().split(/\s+/);
  const command = byName.get(name.toLowerCase());
  if (!command) return;
  try {
    await whileTyping(message, () => command.run(message, args));
  } catch (err) {
    console.error(`${PREFIX}${name} failed`, err);
    await message.reply("Couldn't get that right now, try again in a minute.").catch(() => {});
  }
});

for (const signal of ["SIGINT", "SIGTERM"] as const) {
  process.on(signal, () => {
    void client.destroy().finally(() => process.exit(0));
  });
}

await client.login(need("DISCORD_TOKEN"));
