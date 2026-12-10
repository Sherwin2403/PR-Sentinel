def summarize(rows):
    counts = {}
    for row in rows:
        if counts.has_key(row["type"]):
            counts[row["type"]] += 1
        else:
            counts[row["type"]] = 1
    print "processed %d rows" % len(rows)
    return counts
