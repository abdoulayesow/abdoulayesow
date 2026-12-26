# Abdoulaye Sow

**AI Product Manager and founder. I build AI products and put them in front of real users myself.**

Founder of Improve So, where I build Pulse, a management platform for small businesses. I also lead AI delivery for a global retail enterprise. 13+ years across software engineering, delivery leadership and product.

Houston, TX area. Open to remote work or relocation (Austin, San Francisco, Seattle, New York).

[LinkedIn](https://linkedin.com/in/abdoulaye-sow-44861633) · [Email](mailto:abdoulaye.sow.co@gmail.com) · [Research paper](https://arxiv.org/abs/2310.15612)

---

## Pulse: running a restaurant from one place

Pulse replaced two separate apps with one platform for sales, expenses, deposits, stock, orders and staff. It has three paying clients in Conakry, Guinea, including a restaurant and a pharmacy. The code is private.

**The AI part.** Sita, an assistant built on the Claude API, answers the owner's questions about sales and suppliers, and checks loyalty-point activity against receipts.

**A decision I would defend.** Sita can suggest a customer group to message, but the model never writes the link. An unknown filter would open the full customer list, so application code builds every link. The customer analysis tools are read-only, and they replace customer names with tokens before results reach the model. This does not cover names the owner types in a question.

**Stack:** Next.js, TypeScript, PostgreSQL, Claude API

## Enterprise AI delivery

I lead edge platform engineering and AI delivery for a global retail enterprise.

- Designed and deployed five AI agents, now in production, with GitHub Copilot and Atlassian MCP servers. They handle backlog refinement, Jira cleanup, daily meetings, retrospectives and weekly reports.
- Built Python and Playwright test automation across Google Distributed Cloud and AWS.

## Open source

### [agy-send-message](https://github.com/abdoulayesow/agy-send-message)

Lets sessions of Antigravity CLI, Google's coding agent, find each other, exchange signed messages and wake up when idle, so one agent can ask another a question without a person copying text between terminals. Linux only. It includes an MCP server, hooks, tests and a documented list of limits.

![Two terminal sessions: one asks a question, the idle one wakes up and replies](https://raw.githubusercontent.com/abdoulayesow/agy-send-message/HEAD/docs/demo.gif)

### More repositories

| Repository | What it is | Status |
| :--- | :--- | :--- |
| [agrigui-ai](https://github.com/abdoulayesow/agrigui-ai) | WhatsApp assistant that gives smallholder farmers in Senegal, Guinea and Ivory Coast crop advice, photo diagnosis and market prices, in French | Early pilot, access by invitation. Advice accuracy is not measured yet |
| [congress-trades-experiment](https://github.com/abdoulayesow/congress-trades-experiment) | Paper-trading experiment: can one person, using Claude and public congressional trade disclosures, trade stocks at a profit? Holds the bot, its tests, the studies and a retrospective of what went wrong | Closed in September 2026: it found no demonstrated edge |
| [digital-ledger](https://github.com/abdoulayesow/digital-ledger-for-small-store-0011-2026) | Sales and credit ledger for small shops in Guinea, designed for low-end Android phones and poor connections | Unfinished prototype: sign-in and server sync do not work yet |
| [ride-app](https://github.com/abdoulayesow/ride-app-guinea-project-007-2025) | Product discovery documents for ride-hailing in Guinea: vision, personas, impact map and story map | Documents only, no code yet |

## Other things I have built

The code for these is private. I am happy to walk through it.

- **Call greeting scoring.** Transcribes the first 30 seconds of recorded restaurant calls in French and scores the greeting. In testing, Whisper invented speech from recordings that had none, and staff would have been scored on it. Low-confidence transcripts are now recorded as "no speech" instead of getting a score. Accuracy on labelled real calls is still to be measured.
- **Bip'AI.** Early pilot, tested on my own watch. It reads smartwatch vitals, compares them with personal or default thresholds, and sends alerts on Telegram, with SMS as a fallback. Fixed rules trigger the threshold alerts, so they do not depend on a model. Claude looks for slower patterns and can raise its own alert. It is not a medical device.
- **Hermes.** A personal assistant whose language model runs on my own laptop GPU through Ollama. I use it through Telegram, so the model is local but the messages are not.

## Research

Co-author of [*Machine Translation for Nko: Tools, Corpora and Baseline Results*](https://arxiv.org/abs/2310.15612) (2023), on machine translation for a West African language with few digital resources. Twelve authors, including Chris Piech and Christopher Manning.

## Certifications and education

- Anthropic Foundations Associate (2026)
- Scrum Product Owner AI Essentials (2026), PSPO II (2025), PAL-EBM (2024)
- SAFe Practice Consultant, SPC6 (2018, renewed 2026)
- Master of Engineering, Industrial and Computer Engineering, Polytech Marseille (2013)
