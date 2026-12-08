import argparse
import inventory.models as m

from csv import DictReader
from django.core.management.base import BaseCommand
from typing import TypedDict


class Row(TypedDict):
    custodian: str
    account: str
    name: str
    inventory: str
    serial: str
    quantity: str


class Command(BaseCommand):
    help = "Imports data from CSV file"

    def add_arguments(self, parser):
        parser.add_argument(
            "file",
            type=argparse.FileType("r", encoding="utf-8-sig")
        )

    def log(self, entity, params):
        self.stdout.write(
            self.style.SUCCESS(
                f'Created {entity} "%s"' % params
            )
        )

    def handle(self, *args, **options):
        with options["file"] as file:
            reader = DictReader(file, delimiter=";")
            for row in reader:
                print(row)
                self.process_row(row)

    def process_row(self, row: Row):
        owner_params = {"fullname": row['custodian']}
        owner, created = m.InventoryOwner.objects.get_or_create(**owner_params)
        if created:
            self.log(owner, owner_params)

        group_params = {"owner": owner, "name": row["account"]}
        group, created = m.InventoryGroup.objects.get_or_create(**group_params)
        if created:
            self.log(group, group_params)

        item_params = {"group": group}

        if row["inventory"]:
            item_params["inventory_number"] = row["inventory"]
        else:
            item_params["name"] = row["name"]

        item, created = m.InventoryItem.objects.get_or_create(
            **item_params,
            defaults={
                "name": row["name"],
                "serial_number": row["serial"] or None,
                "quantity": float(row["quantity"])
            }
        )
        if created:
            self.log(item, item_params)
