# SmartSpot — Smart Parking Frontend

A responsive React and TypeScript demo for finding and reserving sample parking spaces.

## Requirements

- Node.js 20 or newer
- npm

## Run locally

From this folder, install the locked dependencies and start the Vite development server:

```powershell
npm ci
npm run dev
```

Open the local URL printed by Vite, usually http://localhost:5173.

## Production build

```powershell
npm run build
npm run preview
```

## Included features

- Responsive landing, sign-in, account creation, and dashboard screens
- Demo profile stored in this browser's local storage
- Browser geolocation when permitted
- Interactive OpenStreetMap view with sample parking markers
- Sample parking availability and prices
- Select an available sample spot and confirm a demo reservation

## Prototype limitations

This frontend is a standalone prototype. It does not connect to the Smart Spot backend or a database. Parking spaces and prices are sample data, and reservations exist only in memory until the page reloads. Sign-in is a demo flow and does not authenticate or verify a password. No payment is processed. The map uses OpenStreetMap tiles and requires an internet connection; GPS requires browser permission.