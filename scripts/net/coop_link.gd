class_name CoopLink
extends RefCounted
## The wire between two co-op players (scripts/net/coop.gd). Two channels: 0 the runner's position
## (unreliable, unordered: a late one is useless), 1 events (reliable: a finish, leaving). Rtc is
## the real one, a direct browser-to-browser WebRTC connection; Loop pairs two in one process for
## the headless tests. Both: poll() every frame, is_open(), failed(), send(ch, bytes), recv().
## With a relay (the server hands out Cloudflare TURN logins, lib/coop.js), Rtc only ever offers the
## relay's address: the others never see your own (owner 2026-11-23, "lets try the cloudflare relay").

const STUN := [{"urls": ["stun:stun.l.google.com:19302"]}]  ## finds each player's public address
const GATHER_S := 1.5  ## s of network candidates gathered before the offer or answer goes up
## Through the relay, its address has to come first (getting one from Cloudflare can take longer than
## GATHER_S): up to this long, then whatever there is.
const RELAY_WAIT_S := 6.0
const MAX_PACKET := 2048  ## the runner's position
const MAX_EVENT := 65536  ## an event (a best run's ghost rides as one)


## Is a direct connection possible in this build? (the browser has WebRTC; the desktop builds don't
## without an add-on)
static func available() -> bool:
	# (desktop: only with the add-on loaded. Without it Godot's stand-in says OK to everything and
	# connects nothing, so asking it isn't enough; client.gd fetches the add-on's library)
	if not OS.has_feature("web") and not ClassDB.class_exists("WebRTCLibPeerConnection"):
		return false
	var pc := WebRTCPeerConnection.new()
	var ok := pc.initialize({"iceServers": STUN}) == OK
	pc.close()
	return ok


## A network candidate that's the relay's address (not this machine's, nor its public one).
static func is_relay(cand: String) -> bool:
	return cand.contains(" typ relay")


## A relay candidate still names where it came from ("raddr": your public address); that goes too
## (the connection never uses it).
static func scrub(cand: String) -> String:
	var re := RegEx.create_from_string(" raddr \\S+ rport \\d+")
	return re.sub(cand, " raddr 0.0.0.0 rport 0", true)


## The relay's servers as the desktop's WebRTC library can use them (owner 2026-11-24, Windows co-op
## stuck on "connecting"): it only speaks TURN over UDP (libjuice: TCP and TLS are skipped), and it
## takes a name's first address, so a PC with IPv6 switched on but no IPv6 route tried the relay's
## IPv6 address and never got a relay candidate. So: UDP only, at the name's IPv4 address.
static func native_ice(ice: Array) -> Array:
	var out := []
	for e in ice:
		if not (e is Dictionary):
			continue
		var urls = e.get("urls", [])
		var keep := []
		for u in (urls if urls is Array else [urls]):
			var url := String(u)
			if url.begins_with("turns:") or url.contains("transport=tcp"):
				continue
			var m := RegEx.create_from_string("^(stun|turn):([^:?]+)(.*)$").search(url)
			if m == null:
				continue
			var host := m.get_string(2)
			var ip := host if host.is_valid_ip_address() else IP.resolve_hostname(host, IP.TYPE_IPV4)
			if ip == "" or not ip.is_valid_ip_address():
				continue
			if m.get_string(1) == "turn" and not m.get_string(3).contains("transport="):
				keep.append("turn:%s%s?transport=udp" % [ip, m.get_string(3)])
			else:
				keep.append("%s:%s%s" % [m.get_string(1), ip, m.get_string(3)])
		if not keep.is_empty():
			var d: Dictionary = (e as Dictionary).duplicate()
			d["urls"] = keep
			out.append(d)
	return out if out.any(func(d): return (d["urls"] as Array).any(func(x): return String(x).begins_with("turn:"))) else ice


## An offer or answer with any of our own addresses taken out (only relay candidates stay, scrubbed).
static func only_relay_sdp(sdp: String) -> String:
	var out := PackedStringArray()
	for line in sdp.split("\n"):
		if line.begins_with("a=candidate:"):
			if not is_relay(line):
				continue
			line = scrub(line)
		out.append(line)
	return "\n".join(out)


static func loop_pair() -> Array:
	var a := Loop.new()
	var b := Loop.new()
	a.other = b
	b.other = a
	return [a, b]


class Loop:
	extends RefCounted
	var other: Loop
	var inbox: Array = []
	var closed := false

	func poll() -> void:
		pass

	func is_open() -> bool:
		return not closed and other != null and not other.closed

	func failed() -> bool:
		return closed or other == null or other.closed

	func send(ch: int, data: PackedByteArray) -> void:
		if is_open():
			other.inbox.append([ch, data])

	func recv() -> Array:
		var out := inbox
		inbox = []
		return out

	func close() -> void:
		closed = true


class Rtc:
	extends RefCounted
	var pc := WebRTCPeerConnection.new()
	var chans: Array[WebRTCDataChannel] = []
	var desc := {}  ## our offer or answer: {type, sdp}
	var cands: Array = []  ## [media, index, name]
	var _desc_at := 0
	var _gave_up := false
	var relay := false  ## only the relay's address goes to the other player

	func _init(ice = null) -> void:
		if not OS.has_feature("web") and ice is Array:
			ice = CoopLink.native_ice(ice)
		relay = ice is Array and not (ice as Array).is_empty()
		var conf := {"iceServers": ice, "iceTransportPolicy": "relay"} if relay else {"iceServers": CoopLink.STUN}
		if pc.initialize(conf) != OK:
			_gave_up = true
			return
		pc.session_description_created.connect(func(type: String, sdp: String):
			pc.set_local_description(type, sdp)
			desc = {"type": type, "sdp": CoopLink.only_relay_sdp(sdp) if relay else sdp}
			_desc_at = Time.get_ticks_msec())
		pc.ice_candidate_created.connect(func(media: String, index: int, cname: String):
			if cands.size() < 48 and (not relay or CoopLink.is_relay(cname)):
				cands.append([media, index, CoopLink.scrub(cname) if relay else cname]))
		# (negotiated ids: both ends make the same two channels, no announcing them)
		chans.append(pc.create_data_channel("pos", {"negotiated": true, "id": 1, "ordered": false, "maxRetransmits": 0}))
		chans.append(pc.create_data_channel("ev", {"negotiated": true, "id": 2}))

	## The host: make the offer.
	func offer() -> void:
		if not _gave_up:
			pc.create_offer()

	## The friend: take the host's offer (the answer follows by itself).
	func take_offer(sdp: String, their: Array) -> void:
		if _gave_up:
			return
		pc.set_remote_description("offer", sdp)
		_add(their)

	## The host: take the friend's answer.
	func take_answer(sdp: String, their: Array) -> void:
		if _gave_up:
			return
		pc.set_remote_description("answer", sdp)
		_add(their)

	func _add(their: Array) -> void:
		for c in their:
			if c is Array and c.size() == 3:
				pc.add_ice_candidate(String(c[0]), int(c[1]), String(c[2]))

	## Our offer or answer with its candidates, once they've had GATHER_S to come in ({} till then).
	func local_signal() -> Dictionary:
		var waited := Time.get_ticks_msec() - _desc_at
		if desc.is_empty() or waited < int(CoopLink.GATHER_S * 1000.0):
			return {}
		if relay and cands.is_empty() and waited < int(CoopLink.RELAY_WAIT_S * 1000.0):
			return {}
		return {"kind": desc["type"], "sdp": desc["sdp"], "cands": cands.duplicate()}

	func poll() -> void:
		if not _gave_up:
			pc.poll()

	## For the log (no addresses): where the connection's got to.
	func info() -> String:
		var st := ["new", "connecting", "connected", "disconnected", "failed", "closed"]
		var g := ["new", "gathering", "complete"]
		return "conn %s, gathering %s, our candidates %d%s, desc %s" % [st[clampi(pc.get_connection_state(), 0, 5)],
			g[clampi(pc.get_gathering_state(), 0, 2)], cands.size(), " (relay only)" if relay else "",
			String(desc.get("type", "none"))]

	func is_open() -> bool:
		return not _gave_up and chans.size() == 2 and chans.all(func(c): return c.get_ready_state() == WebRTCDataChannel.STATE_OPEN)

	func failed() -> bool:
		if _gave_up:
			return true
		var st := pc.get_connection_state()
		# (disconnected can come back by itself: Coop gives up on silence instead)
		return st == WebRTCPeerConnection.STATE_FAILED or st == WebRTCPeerConnection.STATE_CLOSED \
			or chans.any(func(c): return c.get_ready_state() == WebRTCDataChannel.STATE_CLOSED)

	func send(ch: int, data: PackedByteArray) -> void:
		if is_open() and data.size() <= (CoopLink.MAX_EVENT if ch == 1 else CoopLink.MAX_PACKET):
			chans[ch].put_packet(data)

	func recv() -> Array:
		var out := []
		for i in chans.size():
			var c := chans[i]
			while c.get_available_packet_count() > 0:
				var p := c.get_packet()
				if p.size() <= (CoopLink.MAX_EVENT if i == 1 else CoopLink.MAX_PACKET):
					out.append([i, p])
		return out

	func close() -> void:
		for c in chans:
			c.close()
		pc.close()
		_gave_up = true
