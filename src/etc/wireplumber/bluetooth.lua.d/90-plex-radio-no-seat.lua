-- Plex Radio Player: lets Bluetooth audio work on a server with nobody logged in at the screen.
-- (For WirePlumber 0.4; WirePlumber 0.5 reads wireplumber.conf.d/90-bluez-no-seat.conf instead.)
bluez_monitor.properties["with-logind"] = false
