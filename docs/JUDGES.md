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

## Quickest look

The [live demo](https://dellivery-ndr-rescue-1aj4.onrender.com/demo) needs no sign-in: choose a delivery problem and a language, and talk to the agent. It uses
made-up deliveries in the real TMS sandbox and shows what was saved there. Demo chats are not counted on
the dashboard.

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

- Messages are understood by rules on our own server. No outside AI model is used, so customer details
  are not sent to one.
- WhatsApp and SMS are not connected. Customers use a web chat page.
- The dashboard is at `/ops`. Sign in with any name and the password `judge-ndr-rescue-2026`. This public
  login cannot reveal phone numbers.
