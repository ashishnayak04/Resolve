# Resolve live demo

**Opening line**

> I built Resolve to help technical support teams reuse fixes they already verified. Let me show you what happens when a scanner fails twice.

## Before the meeting

Use the [PDF](Resolve.pdf) as an offline backup. For the live demo, start PostgreSQL and run `python demo.py` from the repository root after [setup](../README.md#local-development) and `npm --prefix frontend run build`. Open http://localhost:8010 in a fresh private window. Use localhost exactly so the browser accepts the configured origin. Set browser zoom to 90% on small laptop screens.

This is a private demonstration with synthetic tickets. Use no customer data. Each sample sign-in starts a new workspace. Sign out and open another sample workspace to reset. Ctrl+C removes the disposable schema on graceful shutdown. A forced process termination can leave a temporary schema behind.

## Three-minute walkthrough

| Time | Show | Say |
| --- | --- | --- |
| 0:00 | Open sample workspace. Point out the critical checkout incident. | The queue puts urgent work first. Engineers can open a ticket or search their own sources directly. |
| 0:25 | Click **Try the scanner case** on Overview, then **Run investigation**. | A barcode scanner disconnects every 17 minutes. The evidence is too weak to recommend a fix. |
| 0:55 | Click **Share verified fix** and **Fill sample fix**. Read the fields. | In this example, the engineer traced the fault to a USB power profile and tested it for 20 minutes. Only reviewed fields become knowledge. |
| 1:25 | Confirm the synthetic example and click **Resolve and publish**. | This records the decision, indexes the fix and links it to the original ticket. |
| 1:45 | Click **Create repeat incident**, then **Run investigation** on the second tablet. | Another engineer sees the cause and verification steps without having to find the original engineer. |
| 2:10 | Expand the source, open the full source and follow the original ticket link. | You can check what was actually documented and who published it. |
| 2:35 | Return to **Overview**. Point out one published fix and one other ticket citing it. | We measure when prior evidence resurfaces. A customer pilot will tell us whether it saves time. |
| 2:55 | End on slide eight. | I am looking for introductions to support leads who can evaluate this against their own historical incidents. |

The two sample buttons simulate the engineer's discovery and the repeat incident. They appear only in the scanner demonstration. The index, ranking, publication, source links and counts use the real application and PostgreSQL.

## Optional intelligence walkthrough

Open the second tablet ticket and record a successful synthetic outcome of 25 minutes. Expand Incident DNA to compare the two scanner tickets. In Intelligence, open the scanner group in Patterns, then select scanner in Knowledge graph. Follow the link to the original source. In Rules, enter a hypothetical baseline of 55 minutes and an hourly cost of INR 120. In Impact, explain that the resulting half-hour difference is a scenario estimate based on these inputs. It is not customer traction.

## Questions to expect

- **Who buys it?** The initial hypothesis is a support lead managing recurring technical incidents. A workspace subscription is a proposal to validate with pilots.
- **How does it work without an LLM?** Python normalizes terms and error identifiers. PostgreSQL finds candidate documents. The engine scores passages and extracts documented checks. An operator reviews every action.
- **What can go wrong?** Unfamiliar vocabulary, outdated sources and similar symptoms can produce missed or incorrect matches. Inspect citations. Test with held-out incidents and exclude knowledge written after each incident.
- **What is proven?** The included tests exercise synthetic cases. No customer accuracy, revenue, cost savings or resolution-time improvement has been established.
- **What is ready?** Local product demonstration, workspace roles, tickets, webhook intake, evidence review, verified publication and reuse. Hosted operations, billing, production security review and load testing remain separate work. Current limits are 250 sources and 1,000 tickets per workspace. Writes serialize per schema.
- **What did you build?** Explain your actual role and development tools. The project uses React, FastAPI and PostgreSQL. Its own code implements retrieval, evidence checks and the review workflow. The running product makes no LLM calls.

## Refresh the presentation

Run the backend suite, rebuild the frontend and capture the synthetic Chromium walkthrough. The export uses these screenshots locally. In PowerShell with the development environment active, run:

```powershell
python -m unittest discover -s tests
python -m backend.rag_eval
npm.cmd --prefix frontend run build
python -m playwright install chromium
$env:RESOLVE_E2E_SCREENSHOTS = "artifacts"
python tests/e2e.py
python docs/export_pitch.py
```

Check the numbers on slide seven against the latest test results before sharing an updated deck.
