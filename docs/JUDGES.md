# Note for judges

**Please wake the site before testing.** It runs on free hosting and sleeps after 15 minutes without
visitors.

1. Open <https://dellivery-ndr-rescue-1aj4.onrender.com> and wait until the page loads. This usually takes
   under a minute. If you see an error page, wait a minute and reload.
2. Then start testing. Replies normally take about a second.
3. If you pause for 15 minutes or more, do step 1 again.

**Automated tests:** the first request to a sleeping site can return **502**. Please first request
`GET https://dellivery-ndr-rescue-1aj4.onrender.com/health/ready` until it returns 200, with up to
two minutes of retries, then start.

## Evaluation API

Start a conversation, using your own TMS sandbox key:

```bash
curl -X POST https://dellivery-ndr-rescue-1aj4.onrender.com/api/eval/conversations \
  -H "Content-Type: application/json" \
  -d '{"awb": "YOUR_AWB", "tms_api_key": "YOUR_TMS_KEY"}'
```

Send a customer message, using the `conversation_id` from the first reply:

```bash
curl -X POST https://dellivery-ndr-rescue-1aj4.onrender.com/api/eval/conversations/CONVERSATION_ID/messages \
  -H "Content-Type: application/json" \
  -d '{"text": "Please deliver tomorrow evening"}'
```

- The agent reads each change back. Reply "yes", or the same in Hindi, Hinglish or Tamil, to confirm.
- The response comes after the TMS has answered. If the TMS reaches its limit of 30 requests a minute,
  the app waits for it, so a reply can then take up to about a minute. Please allow 120 seconds.
- After STOP the agent stays silent: `messages` is empty.

## Good to know

- Our own rules read each message first. When they cannot understand one, and AI is switched on, an AI
  model (Claude) suggests the meaning. It cannot write to customers or change the TMS.
- Messages that look like they contain an address are never sent to the AI model. Known names and all
  numbers are removed first.
- WhatsApp and SMS are not connected. Customers use a web chat page.
- The dashboard is at `/ops`. Its password is in the private submission details, not here.
