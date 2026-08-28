# Weekend Showcase Challenge — plan & compliance checklist

**Deadline: Sun 31 Aug 2026, 1:00 PM PT / 20:00 UTC — which is 1:00 AM Mon 1 Sep in Karachi.**
The jacket goes to the first 100 qualifying submissions, so being early matters more than
being perfect. Aim to publish Saturday, not Sunday night.

---

## Rules → where each one is satisfied

| Rule | Status | Where |
|---|---|---|
| Deploys at least one AWS service | ✅ built | Lambda + Lambda Function URL + DynamoDB + IAM + CloudFormation + CloudWatch Logs |
| Free Tier eligible | ✅ built | Lambda free tier; DynamoDB provisioned 5 RCU/5 WCU inside always-free 25/25; TTL deletes unbilled; reserved concurrency 5 |
| Article ≥ 500 words | ✅ 917 words | `article/submission.md` (excluding the code block) |
| Title format `Weekend Showcase Challenge: [Project]` | ✅ | "Weekend Showcase Challenge: Vanish — One-Time Secret Links on AWS Lambda + DynamoDB" |
| Tag `#application` | ⬜ **you add at publish** | Builder Center tag field |
| Project vision | ✅ | "The vision: make the server useless to steal" |
| How you built it | ✅ | "How I built it" |
| AWS architecture | ✅ | Architecture section + `assets/architecture.png` |
| Summer learnings | ✅ | "Four things this summer actually taught me" |
| Repo link | ⬜ **you add** | Replace `[[YOUR-REPO-URL]]` (3 places) |
| Live demo link | ⬜ **you add** | Replace `[[YOUR-FUNCTION-URL]]` (3 places) |
| Shout-out tagging an inspiring builder | ⬜ **you add** | Replace `[[@BUILDER-HANDLE]]` — must be a real builder you actually follow |
| Published on AWS Builder Center | ⬜ **you do** | builder.aws.com |

⚠️ I could not load the official rules page (it renders in JavaScript, which my fetcher can't
execute), so this table is built from the announcement text you pasted. **Open the challenge
page yourself before publishing** and check two things I can't see: whether there are terms
& conditions with eligibility restrictions by country, and whether the tag or title format
has been amended since the announcement.

---

## Timeline

### Today (Fri 28 Aug) — 45 minutes, get it live
1. `unzip vanish.zip && cd vanish`
2. Make sure AWS CLI v2 is configured: `aws sts get-caller-identity`
3. `./deploy.sh` — prints your live URL when it finishes
4. Open the URL, create a secret, open the link in a private window, confirm the second open
   is refused
5. `curl -s <url>healthz` should return `{"ok": true}`

### Today or Sat — 30 minutes, publish the repo
6. Create a public GitHub repo, push the folder
7. Paste `assets/architecture.png` and `assets/screenshot-create.png` into the README on GitHub
   (they're already referenced by relative path, so pushing the `assets/` folder is enough)
8. Add an MIT `LICENSE` file if you want the README's claim to be true

### Sat 29 Aug — 45 minutes, publish the article
9. Open `article/submission.md`, replace the four `[[placeholders]]`, delete the top blockquote
10. Paste into Builder Center, upload the two images where the markdown references them
11. Set the title exactly as written, add the `#application` tag
12. Publish, then re-open the published page and click your own demo link to confirm it works

### Sun 30–31 Aug — buffer
13. Only for fixing anything broken. Do not leave step 12 to Sunday.

---

## Before you press publish

- [ ] Live URL opens for someone who isn't logged into your AWS account
- [ ] The demo secret you created during testing was a fake credential, not a real one
- [ ] All four `[[placeholders]]` replaced — search the article for `[[`
- [ ] The instruction blockquote at the top of the article is deleted
- [ ] Title starts with exactly `Weekend Showcase Challenge:`
- [ ] `#application` tag applied
- [ ] Repo is public (log out and load it, or open it in a private window)
- [ ] The builder you tagged is a real person and the shout-out says something specific

---

## Cost control after the challenge

The endpoint is public and unauthenticated. Reserved concurrency of 5 is the only rate limit.
If you leave it running past the challenge, either put CloudFront + WAF in front of it or set
a billing alarm. When you're done showing it off:

```bash
./destroy.sh
```

That deletes the table, function, URL, role and log group. Nothing keeps billing.
