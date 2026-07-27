# EchoSelf API (v1)

Interactive OpenAPI docs: **`/api/docs`** (schema at `/api/openapi.json`).
All endpoints are JSON; authentication is a signed HttpOnly session cookie.
Mutating endpoints require JSON bodies. IDs are opaque strings.

## Auth
| Method | Path | Notes |
|---|---|---|
| POST | `/v1/auth/register` | email, password (10+), name, timezone |
| POST | `/v1/auth/login` | sets session cookie |
| POST | `/v1/auth/logout` | clears cookie |
| GET | `/v1/auth/me` | current user + setup status |

## Phone
| POST | `/v1/phone/start-verification` | E.164; sim mode returns `debug_code` |
| POST | `/v1/phone/confirm-verification` | code + `consent_to_calls: true` required |
| DELETE | `/v1/phone` | removes number, stops calls |

## Voice
| POST | `/v1/voice/enrollment` | requires `consent_to_cloning: true` + verified phone; returns prompts |
| POST | `/v1/voice/enrollment/{id}/samples` | base64 audio, allow-listed MIME, ≤10 MB |
| POST | `/v1/voice/enrollment/{id}/complete` | creates provider voice (min 3 samples) |
| GET | `/v1/voice/profile` · DELETE `/v1/voice/profile` | status / permanent deletion |
| GET | `/v1/media/{path}?expires&sig` | short-lived signed URLs only |

## Reminders
| POST | `/v1/reminders/interpret` | NL → structured proposal + ambiguities + confirmation text |
| POST | `/v1/reminders` | create from confirmed proposal (times must carry offsets) |
| GET | `/v1/reminders`, `/v1/reminders/{id}` | list (filter `?status=`) / detail |
| PATCH | `/v1/reminders/{id}` | edits; optional `version` for optimistic concurrency |
| POST | `/v1/reminders/{id}/cancel` · `/complete` | validated state transitions |
| DELETE | `/v1/reminders/{id}` | cancel + soft-delete |

## Calls
| GET | `/v1/calls`, `/v1/calls/{id}` | history / detail (status, outcome, cost) |
| GET | `/v1/calls/{id}/transcript` | turns with tool calls + latency |
| GET | `/v1/commitments` | commitments made on calls |
| GET | `/v1/dashboard` | next call, today, completion rate, recent outcomes |

## Goals & preferences
| POST/GET | `/v1/goals` · PATCH/DELETE `/v1/goals/{id}` | |
| GET/PATCH | `/v1/preferences` | style, quiet hours, offsets, opt-out, timezone |

## Privacy
| DELETE | `/v1/privacy/transcripts` | delete all transcripts |
| DELETE | `/v1/account` | full account deletion |

## Webhooks (provider-authenticated)
| POST | `/v1/webhooks/telephony/status` | Twilio status callbacks (signature-verified) |
| POST | `/v1/webhooks/telephony/voice` | TwiML conversation loop |
| POST | `/v1/webhooks/telephony/media` | 501 (Media Streams: future) |
| POST | `/v1/webhooks/calendar` | 501 (calendar: future) |

## Local mode only (`ECHOSELF_ENV=local`)
| GET | `/v1/sim/incoming` | is EchoSelf calling? |
| POST | `/v1/sim/calls/{id}/answer` · `/turn` · `/hangup` · `/decline?busy=` | browser phone |
| GET/POST | `/v1/dev/clock` · `/advance` · `/reset` | shared demo clock |
| POST | `/v1/dev/tick` | force one scheduler pass |

## Ops
| GET | `/v1/health` · `/v1/metrics` | liveness / counters |
