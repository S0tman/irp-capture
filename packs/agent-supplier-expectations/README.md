# Supplier expectations for AI agent products (decision pack v0.1)
What an AI supplier is expected to decide and be able to show. Buyers can send it to a supplier; suppliers can adopt it to answer a buyer's review.

**What this is.** 14 starter decisions, written as things an organisation decides, each with the reason and the options it turned down. Load them into your own ledger, change what doesn't fit, and delete what you don't want. Each one then becomes a decision your agents can check before they act.

**What this is not.** It is not legal advice. It does not make an app or a company compliant with anything. It is a starting point, free to copy and adapt (MIT).

**Two ways to use it**
- **As a company policy (the usual way).** Hold a one-hour session with your IT, security and business owners. Go through the decisions, change what doesn't fit, and adopt them as your written decisions. Nothing needs installing for that.
- **As a trial in the tool (below).** Load them into a local ledger and let `irp gate` check actions against them. A shared company-wide register is not part of the free tool.

**Trying it in the tool**
1. Install: `pip install irp-capture`
2. In your project folder: `irp init`
3. Read the decisions first, then load them. This writes all of them without asking, so delete the ones you don't want afterwards:
   `while IFS= read -r line; do printf '%s' "$line" | irp capture --stdin; done < pack.jsonl`
4. Ask before acting: `irp gate "send an email to a customer on their behalf"`
   You get a verdict of `clear`, `warn` or `block`, with the decision that matched.

**Know the limits.** The gate matches words, not meaning. Treat it as an advisory check that shows what you decided, not as enforcement. It can miss a rewording and it can flag a harmless action. Keep a person in charge of the final call.

**When you need more.** This pack is the free starting point. If you need records that other people can check and trust, with the person identified, a qualified timestamp and a sealed export, see [the paid parts of IRP](https://irp-compliance.xyz/?utm_source=github&utm_medium=pack-readme&utm_campaign=agent-supplier-expectations#pricing). If you would like a partner to run it for you, see [our partners](https://irp-compliance.xyz/partners.html?utm_source=github&utm_medium=pack-readme&utm_campaign=agent-supplier-expectations). Or start free with a [60-second check of your website](https://irp-compliance.xyz/scan.html?utm_source=github&utm_medium=pack-readme&utm_campaign=agent-supplier-expectations).

**Make it yours.** Replace the generic parts (for example the 90 days, the approved list, the spending cap) with your own numbers. A decision you changed on purpose is worth more than one you kept by default.
