
from rest_framework import generics
from rest_framework.permissions import IsAuthenticated

from vendors.serializers.product_manager_store import (
    StoreManagerStoreSerializer,
)
from vendors.views.product_manager import StoreManagerAccessMixin


class StoreManagerStoreDetailView(
    StoreManagerAccessMixin,
    generics.RetrieveAPIView,
):
    """
    Retrieve the store assigned to the authenticated Store Manager.
    """

    serializer_class = StoreManagerStoreSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        assignment = self.get_store_manager_assignment() # type: ignore
        return assignment.store
