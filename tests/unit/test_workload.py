from dbrecovery.experiments.workload import MAX_ID_LENGTH, make_workload


def test_workload_is_deterministic(fixture_tables):
    assert make_workload(fixture_tables) == make_workload(fixture_tables)


def test_delete_set_is_ten_percent_of_original_orders(fixture_tables):
    orders = [o[0] for o in fixture_tables.rows["orders"]]
    wl = make_workload(fixture_tables, delete_fraction=0.5)
    assert len(wl.delete_ids) == round(len(orders) * 0.5)
    assert set(wl.delete_ids) <= set(orders)


def test_at_least_one_order_is_deleted(fixture_tables):
    assert len(make_workload(fixture_tables, delete_fraction=0.01).delete_ids) == 1


def test_new_orders_are_unique_new_and_fit_the_schema(fixture_tables):
    existing = {o[0] for o in fixture_tables.rows["orders"]}
    wl = make_workload(fixture_tables, new_orders=10)
    ids = [o[0] for o in wl.new_orders]
    assert len(ids) == len(set(ids)) == 10
    assert not set(ids) & existing
    assert all(len(i) <= MAX_ID_LENGTH for i in ids)


def test_new_children_belong_to_new_orders(fixture_tables):
    wl = make_workload(fixture_tables, new_orders=10)
    ids = {o[0] for o in wl.new_orders}
    assert wl.new_items and {i[0] for i in wl.new_items} <= ids
    assert wl.new_payments and {p[0] for p in wl.new_payments} <= ids
    customers = {c[0] for c in fixture_tables.rows["customers"]}
    assert {o[1] for o in wl.new_orders} <= customers


def test_updates_change_status_and_never_touch_deleted_orders(fixture_tables):
    status = {o[0]: o[2] for o in fixture_tables.rows["orders"]}
    wl = make_workload(fixture_tables, updates=100, delete_fraction=0.25)
    assert wl.status_updates
    assert all(status[oid] != new for oid, new in wl.status_updates)
    assert not {oid for oid, _ in wl.status_updates} & set(wl.delete_ids)


def test_rows_written_counts_orders_and_children(fixture_tables):
    wl = make_workload(fixture_tables, new_orders=3)
    assert wl.rows_written == len(wl.new_orders) + len(wl.new_items) + len(wl.new_payments)
