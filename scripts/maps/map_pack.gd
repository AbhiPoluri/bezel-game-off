extends RefCounted
## Decodes compact maps (.bzm, tools/map_pack.py has the format): brotli over a header and the
## pieces stored column by column. Numbers come back as round(v * 1000) / 1000.0, the same
## doubles JSON would give (owner: "I want to pack all the cities": 2 MB of JSON in ~80 KB).

const SCALE := 1000.0


static func decode(data: PackedByteArray) -> Dictionary:
	var body := data.decompress_dynamic(-1, FileAccess.COMPRESSION_BROTLI)
	if body.size() < 8 or body.slice(0, 4).get_string_from_ascii() != "BZM1":
		return {}
	var hl := body.decode_u32(4)
	var head = JSON.parse_string(body.slice(8, 8 + hl).get_string_from_utf8())
	if not head is Dictionary:
		return {}
	var off := 8 + hl
	var cols := {}
	var specs: Array = head["cols"]
	var sizes: Array = head["sizes"]
	for c in specs.size():
		var spec: Array = specs[c]
		var name := String(spec[0])
		var t := String(spec[1])
		var n := int(spec[2])
		var size := int(sizes[c])
		var blob := body.slice(off, off + size)
		off += size
		if t == "j":
			var vals: Array = []
			if n > 0:
				var txt := blob.get_string_from_utf8()
				var parsed = JSON.parse_string("[" + txt.replace("\n", ",") + "]")
				if parsed is Array and parsed.size() == n:
					vals = parsed
				else:
					for s in txt.split("\n"):
						vals.append(JSON.parse_string(s))
			cols[name] = vals
		else:
			var vals := PackedFloat64Array()
			var acc := 0
			var scaled := t.begins_with("q")
			if t.ends_with("4"):
				var ds := blob.to_int32_array()
				var dlen := ds.size()
				vals.resize(dlen)
				if scaled:
					for i in dlen:
						acc += ds[i]
						vals[i] = acc / SCALE
				else:
					for i in dlen:
						acc += ds[i]
						vals[i] = float(acc)
			else:
				var ds := blob.to_int64_array()
				var dlen := ds.size()
				vals.resize(dlen)
				if scaled:
					for i in dlen:
						acc += ds[i]
						vals[i] = acc / SCALE
				else:
					for i in dlen:
						acc += ds[i]
						vals[i] = float(acc)
			cols[name] = vals
	var schemas: Array = head["schemas"]
	var seedless := bool(head.get("seedless", false))
	var field_map := {}
	var fields: Array = []  # [op, key, c0, c1, c2]
	var schema_fields: Array = []
	schema_fields.resize(schemas.size())
	var schema_need_seed := PackedByteArray()
	schema_need_seed.resize(schemas.size())
	var any_need_seed := false
	for si in schemas.size():
		var s: Array = schemas[si]
		var kind := String(s[0])
		var sf := PackedInt32Array()
		var has_seed := false
		var has_lit := false
		for kt in s[1]:
			var key := String(kt[0])
			var t := String(kt[1])
			if key == "seed":
				has_seed = true
			elif key == "lit":
				has_lit = true
			var sig: String
			var op: int
			var c0: Variant
			var c1: Variant = null
			var c2: Variant = null
			if t == "id":
				sig = "id"
				op = 0
				c0 = cols["id"]
			elif t == "n":
				sig = "%s|%s|0" % [kind, key]
				op = 1
				c0 = cols[sig]
			elif t == "v3":
				sig = "%s|%s|v3" % [kind, key]
				op = 4
				c0 = cols["%s|%s|0" % [kind, key]]
				c1 = cols["%s|%s|1" % [kind, key]]
				c2 = cols["%s|%s|2" % [kind, key]]
			elif t == "v2":
				sig = "%s|%s|v2" % [kind, key]
				op = 5
				c0 = cols["%s|%s|0" % [kind, key]]
				c1 = cols["%s|%s|1" % [kind, key]]
			elif t.begins_with("v"):
				sig = "%s|%s|%s" % [kind, key, t]
				op = 2
				var arr: Array = []
				for j in int(t.substr(1)):
					arr.append(cols["%s|%s|%d" % [kind, key, j]])
				c0 = arr
			else:
				sig = "%s|%s|j" % [kind, key]
				op = 3
				c0 = cols[sig]
			var fid: int = field_map.get(sig, -1)
			if fid < 0:
				fid = fields.size()
				field_map[sig] = fid
				fields.append([op, key, c0, c1, c2])
			sf.append(fid)
		schema_fields[si] = sf
		if seedless and kind == "windows" and not has_seed and has_lit:
			schema_need_seed[si] = 1
			any_need_seed = true
	var n := int(head["n"])
	var pieces: Array = []
	pieces.resize(n)
	for i in n:
		pieces[i] = {}
	var sch: PackedFloat64Array = cols["schema"]
	var sch_counts := PackedInt32Array()
	sch_counts.resize(schemas.size())
	var sch_i := PackedInt32Array()
	sch_i.resize(n)
	for i in n:
		var si := int(sch[i])
		sch_i[i] = si
		sch_counts[si] += 1
	var fld_counts := PackedInt32Array()
	fld_counts.resize(fields.size())
	for si in schemas.size():
		var cnt := sch_counts[si]
		if cnt > 0:
			for fid in (schema_fields[si] as PackedInt32Array):
				fld_counts[fid] += cnt
	var fld_idx: Array[PackedInt32Array] = []
	fld_idx.resize(fields.size())
	for fid in fields.size():
		if fld_counts[fid] != n:
			var pa := PackedInt32Array()
			pa.resize(fld_counts[fid])
			fld_idx[fid] = pa
		else:
			fld_idx[fid] = PackedInt32Array()
	# Filter schema_fields to only fields that don't span all n pieces (full columns skip indexing)
	var partial_sf: Array = []
	partial_sf.resize(schemas.size())
	for si in schemas.size():
		var psf := PackedInt32Array()
		for fid in (schema_fields[si] as PackedInt32Array):
			if fld_counts[fid] != n:
				psf.append(fid)
		partial_sf[si] = psf
	var fld_pos := PackedInt32Array()
	fld_pos.resize(fields.size())
	for i in n:
		for fid in (partial_sf[sch_i[i]] as PackedInt32Array):
			var pos := fld_pos[fid]
			fld_idx[fid][pos] = i
			fld_pos[fid] = pos + 1
	# Fill each column in a tight typed loop (avoids per-piece dynamic dispatch & dict lookups)
	for fid in fields.size():
		var m := fld_counts[fid]
		if m == 0:
			continue
		var f: Array = fields[fid]
		var op: int = f[0]
		var key: String = f[1]
		var full := (m == n)
		var idxs: PackedInt32Array = fld_idx[fid]
		if op == 0:
			var c0: PackedFloat64Array = f[2]
			if full:
				for j in m:
					(pieces[j] as Dictionary)[key] = "p" + str(int(c0[j]))
			else:
				for j in m:
					(pieces[idxs[j]] as Dictionary)[key] = "p" + str(int(c0[j]))
		elif op == 1:
			var c0: PackedFloat64Array = f[2]
			if full:
				for j in m:
					(pieces[j] as Dictionary)[key] = c0[j]
			else:
				for j in m:
					(pieces[idxs[j]] as Dictionary)[key] = c0[j]
		elif op == 3:
			var c0: Array = f[2]
			if full:
				for j in m:
					(pieces[j] as Dictionary)[key] = c0[j]
			else:
				for j in m:
					(pieces[idxs[j]] as Dictionary)[key] = c0[j]
		elif op == 4:
			var c0: PackedFloat64Array = f[2]
			var c1: PackedFloat64Array = f[3]
			var c2: PackedFloat64Array = f[4]
			if full:
				for j in m:
					(pieces[j] as Dictionary)[key] = [c0[j], c1[j], c2[j]]
			else:
				for j in m:
					(pieces[idxs[j]] as Dictionary)[key] = [c0[j], c1[j], c2[j]]
		elif op == 5:
			var c0: PackedFloat64Array = f[2]
			var c1: PackedFloat64Array = f[3]
			if full:
				for j in m:
					(pieces[j] as Dictionary)[key] = [c0[j], c1[j]]
			else:
				for j in m:
					(pieces[idxs[j]] as Dictionary)[key] = [c0[j], c1[j]]
		else:
			var cs: Array = f[2]
			var dim := cs.size()
			for j in m:
				var v: Array = []
				v.resize(dim)
				for d in dim:
					v[d] = (cs[d] as PackedFloat64Array)[j]
				(pieces[j if full else idxs[j]] as Dictionary)[key] = v
	if any_need_seed:
		for i in n:
			if schema_need_seed[sch_i[i]] != 0:
				# an unlit window grid's stand-in seed (tools/map_pack.py seed_for)
				var p: Dictionary = pieces[i]
				var pid := String(p.get("id", "p0"))
				p["seed"] = float((int(pid.substr(1)) * 2654435761) % (1 << 30))
	var m: Dictionary = (head["meta"] as Dictionary).duplicate()
	m["pieces"] = pieces
	return m
