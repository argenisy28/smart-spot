
import { useEffect, useState } from 'react'
import {
  MapContainer,
  TileLayer,
  CircleMarker,
  Popup,
  useMap
} from 'react-leaflet'
import 'leaflet/dist/leaflet.css'

type Profile = {
  name: string
  email: string
}

type ParkingSpot = {
  id: number
  name: string
  distance: string
  price: string
  available: boolean
  lat: number
  lng: number
}

const defaultCenter: [number, number] = [18.2208, -66.5901]

function MapUpdater({ center }: { center: [number, number] }) {
  const map = useMap()

  useEffect(() => {
    map.flyTo(center, 15, { duration: 1.5 })
  }, [center, map])

  return null
}

function App() {
  const [page, setPage] = useState<'home' | 'login' | 'signup' | 'dashboard'>('home')
  const [profile, setProfile] = useState<Profile | null>(() => {
    const saved = localStorage.getItem('smartspot-demo-profile')
    return saved ? JSON.parse(saved) : null
  })

  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [message, setMessage] = useState('')
  const [location, setLocation] = useState<[number, number] | null>(null)
  const [locationStatus, setLocationStatus] = useState('Location not enabled')
  const [selectedSpot, setSelectedSpot] = useState<ParkingSpot | null>(null)
  const [reservation, setReservation] = useState<string | null>(null)

  useEffect(() => {
    if (page !== 'dashboard') return

    if (!navigator.geolocation) {
      setLocationStatus('Geolocation is not supported by this browser')
      return
    }

    setLocationStatus('Requesting your location...')

    const watchId = navigator.geolocation.watchPosition(
      (position) => {
        setLocation([
          position.coords.latitude,
          position.coords.longitude
        ])
        setLocationStatus('Your location is updating')
      },
      (error) => {
        if (error.code === 1) {
          setLocationStatus('Location permission denied. Enable it in your browser.')
        } else {
          setLocationStatus('Unable to get your location. Try again.')
        }
      },
      {
        enableHighAccuracy: true,
        maximumAge: 5000,
        timeout: 15000
      }
    )

    return () => navigator.geolocation.clearWatch(watchId)
  }, [page])

  const center = location ?? defaultCenter

  // These are sample parking locations for the frontend demonstration.
  // They are not live parking availability data.
  const parkingSpots: ParkingSpot[] = [
    {
      id: 1,
      name: 'SmartSpot Parking A',
      distance: 'Nearby',
      price: '$2.00 / hour',
      available: true,
      lat: center[0] + 0.003,
      lng: center[1] + 0.003
    },
    {
      id: 2,
      name: 'SmartSpot Parking B',
      distance: 'Nearby',
      price: '$1.50 / hour',
      available: true,
      lat: center[0] - 0.002,
      lng: center[1] + 0.004
    },
    {
      id: 3,
      name: 'SmartSpot Parking C',
      distance: 'Nearby',
      price: '$3.00 / hour',
      available: false,
      lat: center[0] + 0.001,
      lng: center[1] - 0.004
    },
    {
      id: 4,
      name: 'SmartSpot Parking D',
      distance: 'Nearby',
      price: '$2.50 / hour',
      available: true,
      lat: center[0] - 0.004,
      lng: center[1] - 0.002
    }
  ]

  function createAccount(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()

    if (password.length < 6) {
      setMessage('Password must contain at least 6 characters.')
      return
    }

    const newProfile = { name, email }
    localStorage.setItem('smartspot-demo-profile', JSON.stringify(newProfile))
    setProfile(newProfile)
    setMessage('')
    setPassword('')
    setPage('dashboard')
  }

  function signIn(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()

    const saved = localStorage.getItem('smartspot-demo-profile')

    if (!saved) {
      setMessage('No demo account found. Please create an account first.')
      return
    }

    const savedProfile: Profile = JSON.parse(saved)

    if (savedProfile.email.toLowerCase() !== email.toLowerCase()) {
      setMessage('Email not found. Please check your email or create an account.')
      return
    }

    if (!password) {
      setMessage('Please enter your password.')
      return
    }

    setProfile(savedProfile)
    setMessage('')
    setPassword('')
    setPage('dashboard')
  }

  function signOut() {
    localStorage.removeItem('smartspot-demo-profile')
    setProfile(null)
    setSelectedSpot(null)
    setReservation(null)
    setPage('home')
  }

  function goHome() {
    setPage('home')
    setMessage('')
  }

  function openDashboard() {
    if (profile) {
      setPage('dashboard')
    } else {
      setPage('login')
    }
  }

  return (
    <div className="smartspot">
      <header className="navbar">
        <button className="brand" onClick={goHome}>
          <span className="brand-icon">S</span>
          <span>Smart<span className="brand-accent">Spot</span></span>
        </button>

        <nav className="nav-links">
          <button onClick={goHome}>Home</button>
          {profile ? (
            <button onClick={openDashboard}>Dashboard</button>
          ) : (
            <>
              <button onClick={() => setPage('login')}>Sign in</button>
              <button className="nav-cta" onClick={() => setPage('signup')}>
                Create account
              </button>
            </>
          )}
        </nav>

        {profile && (
          <button className="profile-chip" onClick={signOut}>
            {profile.name} · Sign out
          </button>
        )}
      </header>

      {page === 'home' && (
        <main className="hero">
          <div className="hero-content">
            <div className="eyebrow">
              <span className="live-dot" />
              SMART PARKING MADE SIMPLE
            </div>
            <h1>
              Find your spot.
              <br />
              <span>Save your time.</span>
            </h1>
            <p>
              Discover parking locations, check availability, and manage
              your parking experience with SmartSpot.
            </p>
            <div className="hero-actions">
              <button className="primary-button" onClick={() => setPage('signup')}>
                Create your account <span>→</span>
              </button>
              <button className="secondary-button" onClick={() => setPage('login')}>
                Sign in
              </button>
            </div>
            <div className="hero-note">
              <span>⌖</span> Your parking experience, all in one place.
            </div>
          </div>

          <div className="hero-visual">
            <div className="visual-glow" />
            <div className="preview-card">
              <div className="preview-top">
                <div>
                  <span className="preview-label">PARKING OVERVIEW</span>
                  <h3>Find a parking spot</h3>
                </div>
                <span className="preview-live">DEMO</span>
              </div>
              <div className="preview-map">
                <div className="map-road road-one" />
                <div className="map-road road-two" />
                <div className="map-road road-three" />
                <span className="map-pin pin-one">P</span>
                <span className="map-pin pin-two">P</span>
                <span className="map-pin pin-three">P</span>
                <span className="map-you">YOU</span>
              </div>
              <div className="preview-bottom">
                <div><strong>03</strong><span>Available spots</span></div>
                <div><strong>01</strong><span>Occupied spots</span></div>
                <div><strong>24/7</strong><span>Easy access</span></div>
              </div>
            </div>
            <div className="floating-tag">⌖ Location-based parking</div>
          </div>
        </main>
      )}

      {(page === 'login' || page === 'signup') && (
        <main className="auth-layout">
          <div className="auth-decoration">
            <span className="auth-symbol">S</span>
            <h2>Parking smarter starts here.</h2>
            <p>One platform to make your parking experience easier.</p>
            <div className="auth-decoration-line" />
          </div>

          <section className="auth-panel">
            <button className="back-link" onClick={goHome}>← Back to home</button>
            <div className="auth-heading">
              <span className="eyebrow">WELCOME TO SMARTSPOT</span>
              <h1>{page === 'signup' ? 'Create your account' : 'Welcome back'}</h1>
              <p>
                {page === 'signup'
                  ? 'Enter your information to get started.'
                  : 'Sign in to access your parking dashboard.'}
              </p>
            </div>

            <form onSubmit={page === 'signup' ? createAccount : signIn} className="auth-form">
              {page === 'signup' && (
                <label>
                  Full name
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Your name"
                    required
                  />
                </label>
              )}

              <label>
                Email address
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  required
                />
              </label>

              <label>
                Password
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="At least 6 characters"
                  minLength={6}
                  required
                />
              </label>

              {message && <div className="form-message">{message}</div>}

              <button className="primary-button full-button" type="submit">
                {page === 'signup' ? 'Create account' : 'Sign in'} <span>→</span>
              </button>
            </form>

            <p className="auth-switch">
              {page === 'signup' ? 'Already have an account?' : "Don't have an account?"}
              <button onClick={() => {
                setMessage('')
                setPage(page === 'signup' ? 'login' : 'signup')
              }}>
                {page === 'signup' ? 'Sign in' : 'Create account'}
              </button>
            </p>
            <p className="demo-notice">
              Demo prototype: account details are stored locally in this browser.
              This is not secure production authentication.
            </p>
          </section>
        </main>
      )}

      {page === 'dashboard' && (
        <main className="dashboard">
          <div className="dashboard-heading">
            <div>
              <span className="eyebrow">SMARTSPOT OVERVIEW</span>
              <h1>Good day, {profile?.name || 'Driver'}.</h1>
              <p>Find available parking around your current location.</p>
            </div>
            <button className="secondary-button" onClick={signOut}>Sign out</button>
          </div>

          <div className="stats-grid">
            <div className="stat-card">
              <span className="stat-icon">⌖</span>
              <span className="stat-label">YOUR LOCATION</span>
              <strong>{location ? 'GPS active' : 'Not connected'}</strong>
              <small>{locationStatus}</small>
            </div>
            <div className="stat-card">
              <span className="stat-icon">P</span>
              <span className="stat-label">SAMPLE AVAILABLE</span>
              <strong>3 spots</strong>
              <small>Demonstration data</small>
            </div>
            <div className="stat-card">
              <span className="stat-icon">◷</span>
              <span className="stat-label">YOUR RESERVATION</span>
              <strong>{reservation || 'No reservation'}</strong>
              <small>Demo reservation status</small>
            </div>
          </div>

          <div className="dashboard-grid">
            <section className="map-panel">
              <div className="panel-heading">
                <div>
                  <h2>Live location map</h2>
                  <p>{locationStatus}</p>
                </div>
                <button
                  className="small-button"
                  onClick={() => {
                    if (!navigator.geolocation) {
                      setLocationStatus('Geolocation is not supported')
                      return
                    }
                    setLocationStatus('Updating location...')
                    navigator.geolocation.getCurrentPosition(
                      (position) => {
                        setLocation([
                          position.coords.latitude,
                          position.coords.longitude
                        ])
                        setLocationStatus('Your location updated')
                      },
                      () => setLocationStatus('Location unavailable. Check browser permission.')
                    )
                  }}
                >
                  Update location
                </button>
              </div>

              <div className="map-container">
                <MapContainer
                  center={center}
                  zoom={13}
                  scrollWheelZoom={true}
                  className="leaflet-map"
                >
                  <MapUpdater center={center} />
                  <TileLayer
                    attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                  />

                  {location && (
                    <CircleMarker
                      center={location}
                      radius={11}
                      pathOptions={{
                        color: '#ffffff',
                        weight: 3,
                        fillColor: '#4b91ff',
                        fillOpacity: 1
                      }}
                    >
                      <Popup>Your current GPS location</Popup>
                    </CircleMarker>
                  )}

                  {parkingSpots.map((spot) => (
                    <CircleMarker
                      key={spot.id}
                      center={[spot.lat, spot.lng]}
                      radius={9}
                      pathOptions={{
                        color: '#ffffff',
                        weight: 2,
                        fillColor: spot.available ? '#20c997' : '#ef6474',
                        fillOpacity: 1
                      }}
                      eventHandlers={{
                        click: () => setSelectedSpot(spot)
                      }}
                    >
                      <Popup>
                        <strong>{spot.name}</strong>
                        <br />
                        {spot.available ? 'Available' : 'Occupied'}
                        <br />
                        {spot.price}
                      </Popup>
                    </CircleMarker>
                  ))}
                </MapContainer>
              </div>

              <div className="map-legend">
                <span><i className="legend-dot you-dot" /> Your location</span>
                <span><i className="legend-dot available-dot" /> Available (demo)</span>
                <span><i className="legend-dot occupied-dot" /> Occupied (demo)</span>
              </div>
            </section>

            <aside className="spots-panel">
              <div className="panel-heading">
                <div>
                  <h2>Nearby parking</h2>
                  <p>Sample parking spaces</p>
                </div>
                <span className="spot-count">4</span>
              </div>

              <div className="spots-list">
                {parkingSpots.map((spot) => (
                  <button
                    key={spot.id}
                    className={`spot-item ${selectedSpot?.id === spot.id ? 'selected' : ''}`}
                    onClick={() => setSelectedSpot(spot)}
                  >
                    <span className={`spot-status ${spot.available ? 'is-available' : 'is-occupied'}`} />
                    <span className="spot-info">
                      <strong>{spot.name}</strong>
                      <small>{spot.distance} · {spot.price}</small>
                    </span>
                    <span className="spot-arrow">→</span>
                  </button>
                ))}
              </div>

              {selectedSpot && (
                <div className="selected-spot">
                  <span className="eyebrow">SELECTED PARKING</span>
                  <h3>{selectedSpot.name}</h3>
                  <p>{selectedSpot.available ? 'This sample spot is available.' : 'This sample spot is occupied.'}</p>
                  <strong>{selectedSpot.price}</strong>
                  <button
                    className="primary-button full-button"
                    disabled={!selectedSpot.available}
                    onClick={() => setReservation(selectedSpot.name)}
                  >
                    {selectedSpot.available ? 'Reserve demo spot' : 'Unavailable'}
                  </button>
                  {reservation === selectedSpot.name && (
                    <p className="success-message">Demo reservation confirmed!</p>
                  )}
                </div>
              )}
              <p className="demo-notice">
                Parking markers, prices, and availability are sample data.
                They are not connected to real parking facilities.
              </p>
            </aside>
          </div>
        </main>
      )}

      <footer className="footer">
        <button className="footer-brand" onClick={goHome}>SmartSpot</button>
        <span>Smarter parking starts here.</span>
        <span>© 2026 SmartSpot</span>
      </footer>
    </div>
  )
}

export default App
