# ExciseShield Field Native

React Native / Expo scaffold for the officer field app.

It consumes the same backend APIs as the runnable PWA:

- `GET /api/v1/alerts/today`
- `POST /api/v1/officer-feedback`

Run after installing dependencies:

```bash
npm install
npm run android
```

For the current local backend, update `API_BASE` in `App.js` to the machine IP address reachable from the Android/iOS device.
