from django.urls import include, path


urlpatterns = [

    # ============================================================
    # PUBLIC PRODUCT API (customer-facing)
    # ============================================================
    #
    # GET /api/vendors/public/products/
    # GET /api/vendors/public/products/me/
    # GET /api/vendors/public/products/<uuid>/
    #
    path(
        "public/products/",
        include("vendors.urls.product_public"),
    ),

    # ============================================================
    # VENDOR PRODUCT API
    # ============================================================
    #
    # All vendor-side product routes (base CRUD, options,
    # variants, variant option values, images) now live in a
    # single module. This eliminates four overlapping
    # includes that previously mounted the same "products/"
    # prefix and relied on Django's include ordering.
    #
    path(
        "products/",
        include("vendors.urls.product"),
    ),

    # ============================================================
    # VENDOR FULFILLMENTS
    # ============================================================
    #
    # Method	Endpoint	                        Purpose
    # GET	    /api/vendors/profiles/	            List accessible profiles
    # POST	/api/vendors/profiles/	            Create your own profile
    # GET	    /api/vendors/profiles/{id}/	        Retrieve a profile
    # PUT	    /api/vendors/profiles/{id}/	        Replace editable profile fields
    # PATCH	/api/vendors/profiles/{id}/	        Partially update a profile
    # DELETE	/api/vendors/profiles/{id}/	        Delete a profile; staff only
    # PATCH	/api/vendors/profiles/{id}/verify/	Approve or reject; staff only
    path(
        "fulfillments/",
        include("vendors.urls.fulfillments"),
    ),


    # ============================================================
    # VENDOR PROFILE API
    # ============================================================
    #
    path(
        "profiles/",
        include("vendors.urls.vendors_profile"),
    )
]