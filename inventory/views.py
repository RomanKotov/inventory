from django.contrib.admin.models import LogEntry, CHANGE
from django.contrib.contenttypes.models import ContentType
from django.db.models import Prefetch, Q
from django.http import HttpRequest, HttpResponseNotAllowed
from django.shortcuts import render, get_object_or_404
import inventory.models as m


def index(request: HttpRequest):
    owners = m.InventoryOwner.active.all()
    return render(request, "inventory/home.html", {
        "owners": owners
    })


def owner_page(request: HttpRequest, owner_id: int):
    owner = get_object_or_404(m.InventoryOwner.active, pk=owner_id)
    selected_tags = set(request.GET.getlist('tag'))
    search = request.GET.get("search", "")

    tags_query = dict(tags__id__in=selected_tags) if selected_tags else {}

    related_items = (
        m.InventoryItem.active
        .prefetch_related(
            Prefetch("tags", queryset=m.Tag.active.all())
        )
        .filter(
            Q(name__contains=search)
            | Q(serial_number__contains=search)
            | Q(inventory_number__contains=search)
            | Q(quantity__contains=search),
            **tags_query
        )
    )
    groups = (
        m.InventoryGroup.active.filter(owner_id=owner_id)
        .prefetch_related(
            Prefetch("inventoryitem_set", queryset=related_items),
        )
    )

    template = "inventory/owner.html"
    if request.htmx.request_type == 'partial':
        template += "#inventory-tables"

    return render(
        request,
        template,
        {
            "owner": owner,
            "groups": groups,
            "search": search,
            "tags": m.Tag.active.all(),
            "selected_tags": selected_tags
        }
    )


def item_page(
        request: HttpRequest, owner_id: int, group_id: int, item_id: int
):
    item = get_item_or_404(owner_id, group_id, item_id)
    tags = m.Tag.active.filter(inventoryitem=item)
    locations = (
        m.LocationHistory.active
        .filter(inventory_item_id=item_id)
        .order_by('-created_at')
        .prefetch_related('location')
    )
    comments = (
        m.Comment.active
        .filter(inventory_item=item)
        .order_by('created_at')
        .prefetch_related('author')
    )
    return render(
        request,
        "inventory/item.html",
        {
            "item": item,
            "tags": tags,
            "locations": locations,
            "comments": comments
        }
    )


def edit_table_item(
        request: HttpRequest, owner_id: int, group_id: int, item_id: int
):
    item = get_item_or_404(owner_id, group_id, item_id)
    base_template = "inventory/owner.html"
    default_args = {
        "item": item,
        "owner": get_object_or_404(
            m.InventoryOwner.active.all(),
            id=owner_id
        ),
        "group": get_object_or_404(
            m.InventoryGroup.active.all(),
            id=group_id
        ),
        "selected_tags": {t.id for t in item.tags.all()},
        "active_tags": m.Tag.active.all()
    }
    match request.method:
        case "GET":
            return render(
                request,
                base_template + "#table-row-edit",
                default_args
            )
        case "DELETE":
            return render(
                request,
                base_template + "#table-row",
                default_args
            )
        case "POST":
            changed_item = change_tags(
                request, item, set(request.POST.getlist('tag'))
            )
            return render(
                request,
                base_template + "#table-row",
                {**default_args, "item": changed_item}
            )
        case _:
            return HttpResponseNotAllowed(["GET", "DELETE", "POST"])


def change_tags(
        request: HttpRequest,
        item: m.InventoryItem,
        tag_ids: set[str],
) -> m.InventoryItem:
    all_tags = m.Tag.active.all()
    selected_tags = [t for t in all_tags if str(t.id) in tag_ids]

    item.tags.clear()
    for tag in selected_tags:
        item.tags.add(tag)

    new_tags = ", ".join(map(str, selected_tags))
    change_message = f"Set tags to [{new_tags}]"
    LogEntry.objects.log_actions(
        user_id=request.user.id,
        queryset=[item],
        action_flag=CHANGE,
        change_message=change_message
    )
    return item


def get_item_or_404(
        owner_id: int, group_id: int, item_id: int
) -> m.InventoryItem:
    return get_object_or_404(
        m.InventoryItem.active.all(),
        id=item_id,
        group_id=group_id,
        group__status=m.Status.ACTIVE,
        group__owner_id=owner_id,
        group__owner__status=m.Status.ACTIVE
    )
