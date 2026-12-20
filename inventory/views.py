from django import forms
from django.contrib.admin.models import LogEntry, CHANGE, ADDITION, DELETION
from django.db.models import Prefetch, Q
from django.http import HttpRequest, HttpResponse, HttpResponseNotAllowed
from django.shortcuts import render, get_object_or_404, redirect, reverse
import inventory.models as m
import inventory.forms as f


def index(request: HttpRequest):
    owners = m.InventoryOwner.active.all()
    return render(request, "inventory/home.html", {
        "owners": owners
    })


def owner_page(request: HttpRequest, owner_id: int):
    owner = get_object_or_404(m.InventoryOwner.active, pk=owner_id)
    selected_tags = set(request.GET.getlist('tag'))
    selected_location = request.GET.get("location")
    search = request.GET.get("search", "")
    selected_item = request.GET.get("modalSelected", "")
    selected_item_context = {}

    if selected_item:
        selected_item_context = fetch_selected_item_context(
            request,
            selected_item,
            active_tab=request.GET.get("currentModalTab", "about")
        )

    tags_query = dict(tags__id__in=selected_tags) if selected_tags else {}

    match selected_location:
        case "":
            location_query = {}
        case "-":
            location_query = {"location_id__isnull": True}
        case _:
            location_query = {"location_id": selected_location}

    related_items = (
        m.InventoryItem.active
        .distinct()
        .select_related("location")
        .prefetch_related(
            Prefetch("tags", queryset=m.Tag.active.all())
        )
        .filter(
            Q(name__contains=search)
            | Q(serial_number__contains=search)
            | Q(inventory_number__contains=search)
            | Q(quantity__contains=search),
            **tags_query,
            **location_query
        )
        .order_by("inventory_number", "id")
    )
    groups = (
        m.InventoryGroup.active.filter(owner_id=owner_id)
        .prefetch_related(
            Prefetch("inventoryitem_set", queryset=related_items),
        )
        .order_by('owner_id', 'name')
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
            "locations": m.Location.active.all(),
            "selected_location": selected_location,
            "selected_tags": selected_tags,
            "selected_item": selected_item_context
        }
    )


def fetch_selected_item_context(
        request: HttpRequest,
        item_id: int,
        active_tab: str = "about",
        form: forms.BaseForm | None = None
):
    item = get_item_or_404(item_id)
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
        .order_by('-created_at')
        .prefetch_related('author')
    )
    return {
        "item": item,
        "tags": tags,
        "locations": locations,
        "comments": comments,
        "active_tab": active_tab,
        "form": form or f.CommentForm()
    }


def table_item_actions(request: HttpRequest, action: str):
    item_id = request.GET.get("item", None)
    base_template = "inventory/owner.html"
    match (request.method, action):
        case "GET", "show":
            return render(
                request,
                base_template + "#table-row",
                table_item_context(item_id)
            )

        case "GET", "copy":
            item = get_item_or_404(item_id)
            group = get_object_or_404(
                m.InventoryGroup.active,
                pk=request.GET.get("group")
            )
            item_context = basic_table_item_context(
                [t.id for t in item.tags.all()]
            )
            return render(
                request,
                base_template + "#table-row-new",
                {
                    **item_context,
                    "group": group,
                    "form": f.ItemForm(instance=item)
                }
            )

        case "GET", "new":
            group = get_object_or_404(
                m.InventoryGroup.active,
                pk=request.GET.get("group")
            )
            return render(
                request,
                base_template + "#table-row-new",
                {
                    "group": group,
                    "active_tags": m.Tag.active.all(),
                    "form": f.ItemForm()
                }
            )

        case "GET", "edit":
            item_context = table_item_context(item_id)
            return render(
                request,
                base_template + "#table-row-edit",
                {
                    **item_context,
                    "form": f.ItemForm(instance=item_context["item"])
                }
            )

        case "POST", "save" if item_id:
            item = get_item_or_404(item_id)
            changed_item = maybe_change_location(
                request, item, request.POST.get('location')
            )
            changed_item = maybe_change_tags(
                request, changed_item, set(request.POST.getlist('tag'))
            )
            form = f.ItemForm(request.POST, instance=changed_item)
            if form.is_valid():
                item = form.save()
                LogEntry.objects.log_actions(
                    user_id=request.user.id,
                    queryset=[changed_item],
                    action_flag=CHANGE,
                )
                redirect_url = reverse("table-item-actions", args=["show"])
                return redirect(redirect_url + f"?item={changed_item.id}")

            return render(
                request,
                base_template + "#table-row-edit",
                table_item_context(item_id, {"form": form})
            )

        case "POST", "save":
            form = f.ItemForm(request.POST)
            group = get_object_or_404(
                m.InventoryGroup.active,
                pk=request.GET.get("group")
            )
            if form.is_valid():
                form.instance.group = group
                item = form.save()
                LogEntry.objects.log_actions(
                    user_id=request.user.id,
                    queryset=[item],
                    action_flag=ADDITION,
                )
                changed_item = maybe_change_tags(
                    request, item, set(request.POST.getlist('tag'))
                )
                redirect_url = reverse("table-item-actions", args=["show"])
                return redirect(redirect_url + f"?item={item.id}")

            return render(
                request,
                base_template + "#table-row-edit",
                {
                    **basic_table_item_context(
                        set(request.POST.getlist('tag', []))
                    ),
                    "group": group,
                    "form": form,
                }
            )

        case "DELETE", "cancel":
            return HttpResponse()

        case _:
            return HttpResponseNotAllowed(["GET", "POST", "DELETE"])


def table_item_context(item_id: str, extra: dict = None) -> dict:
    if not extra:
        extra = {}

    item = get_item_or_404(item_id)
    return {
        **basic_table_item_context(
            [t.id for t in item.tags.all()]
        ),
        "item": item,
        **extra
    }


def basic_table_item_context(selected_tags: list[str]) -> dict:
    return {
        "locations": m.Location.active.all(),
        "selected_tags": {str(x) for x in selected_tags},
        "active_tags": m.Tag.active.all(),
    }


def modal_item_actions(
        request: HttpRequest,
        item_id: int,
        action: str
):
    active_tab = "about"
    form = None
    comment = None
    base_template = "inventory/item.html"
    extra_context = {}
    template = ''

    match (request.method, action):
        case "GET", "show":
            pass

        case "GET", "edit-comment":
            comment = get_object_or_404(
                m.Comment.active.filter(author=request.user),
                pk=request.GET.get("id")
            )
            template = "#edit-comment"
            extra_context = {"comment": comment}
            form = f.CommentForm(
                {"comment": comment.text}
            )

        case "GET", "show-comment":
            comment = get_object_or_404(
                m.Comment.active.filter(author=request.user),
                pk=request.GET.get("id")
            )
            template = "#show-comment"
            extra_context = {"comment": comment}

        case "POST", "edit-comment":
            template = "#edit-comment"
            comment = get_object_or_404(
                m.Comment.active.filter(author=request.user),
                pk=request.GET.get("id")
            )
            form = f.CommentForm(request.POST)
            extra_context = {"comment": comment}
            if form.is_valid():
                old_text = comment.text
                new_text = form.cleaned_data["comment"]
                if new_text != old_text:
                    comment.text = new_text
                    comment.save()
                    LogEntry.objects.log_actions(
                        user_id=request.user.id,
                        queryset=[comment],
                        action_flag=CHANGE,
                        change_message=(
                            f"Comment updated: {old_text} -> {comment}"
                        )
                    )
                redirect_url = reverse(
                    "modal-item-actions",
                    args=(comment.object_id, "show-comment")
                )
                return redirect(redirect_url + f"?id={comment.id}")

        case "POST", "create-comment":
            item = get_item_or_404(item_id)
            form = f.CommentForm(request.POST or None)
            active_tab = "comments"
            if form.is_valid():
                comment = m.Comment.objects.create(
                    content_object=item,
                    text=form.cleaned_data["comment"],
                    author=request.user
                )
                LogEntry.objects.log_actions(
                    user_id=request.user.id,
                    queryset=[item],
                    action_flag=CHANGE,
                    change_message=f"New comment: {comment}"
                )
                LogEntry.objects.log_actions(
                    user_id=request.user.id,
                    queryset=[comment],
                    action_flag=ADDITION,
                    change_message=f"New comment: {comment}"
                )
            form = f.CommentForm()
        case _:
            return HttpResponseNotAllowed(["GET", "POST"])

    selected_item_data = fetch_selected_item_context(
        request,
        item_id,
        active_tab=active_tab,
        form=form
    )
    return render(
        request,
        base_template + template,
        {**extra_context, "s": selected_item_data}
    )


def maybe_change_tags(
        request: HttpRequest,
        item: m.InventoryItem,
        tag_ids: set[str],
) -> m.InventoryItem:
    all_tags = m.Tag.active.all()
    selected_tags = [t for t in all_tags if str(t.id) in tag_ids]

    if list(item.tags.all()) == selected_tags:
        return item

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


def maybe_change_location(
        request: HttpRequest,
        item: m.InventoryItem,
        location_id: str,
) -> m.InventoryItem:
    if not (item.location or location_id):
        return item

    if str(item.location_id) == location_id:
        return item

    if item.location and not location_id:
        old_location = item.location
        item.location = None
        item.save()
        LogEntry.objects.log_actions(
            user_id=request.user.id,
            queryset=[item],
            action_flag=DELETION,
            change_message=f"Deleted location {old_location}"
        )
        return item

    item.location = get_object_or_404(m.Location.active.all(), id=location_id)
    item.save()
    history_item = m.LocationHistory.objects.create(
        location=item.location,
        inventory_item=item,
        author=request.user
    )
    LogEntry.objects.log_actions(
        user_id=request.user.id,
        queryset=[item],
        action_flag=CHANGE,
        change_message=f"New location {item.location}"
    )
    LogEntry.objects.log_actions(
        user_id=request.user.id,
        queryset=[history_item],
        action_flag=ADDITION,
        change_message=f"New location {item.location}"
    )
    return item


def get_item_or_404(item_id: int) -> m.InventoryItem:
    return get_object_or_404(
        m.InventoryItem.active.all(),
        id=item_id,
        group__status=m.Status.ACTIVE,
        group__owner__status=m.Status.ACTIVE
    )
