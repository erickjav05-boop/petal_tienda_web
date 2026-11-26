from flask import Blueprint, redirect, render_template, request, url_for
from ..models import Product, Category, Guide, Notice

store_bp = Blueprint("store", __name__)

@store_bp.get("/")
def home():
    products = Product.query.filter_by(activo=True).order_by(Product.destacado.desc(), Product.id.desc()).limit(8).all()
    categories = Category.query.all()
    guides = Guide.query.filter_by(publicado=True).order_by(Guide.created_at.desc()).limit(3).all()
    return render_template("store/home.html", products=products, categories=categories, guides=guides)

@store_bp.get("/catalogo")
def catalog():
    q = request.args.get("q", "").strip()
    category_id = request.args.get("categoria", type=int)

    query = Product.query.filter_by(activo=True)
    if q:
        query = query.filter(Product.nombre.ilike(f"%{q}%"))
    if category_id:
        query = query.join(Product.categorias).filter(Category.id == category_id)

    products = query.order_by(Product.nombre).all()
    categories = Category.query.order_by(Category.nombre).all()

    # Agrupar productos activos por categoría
    grouped_categories = []
    for cat in categories:
        if category_id and cat.id != category_id:
            continue
        cat_products = [p for p in cat.productos if p.activo and (not q or q.lower() in p.nombre.lower())]
        if cat_products:
            grouped_categories.append({
                "category": cat,
                "products": cat_products,
            })

    return render_template(
        "store/catalog.html",
        products=products,
        categories=categories,
        grouped_categories=grouped_categories,
        selected_category=category_id,
        q=q,
    )

@store_bp.get("/producto/<slug>")
def product_detail(slug):
    product = Product.query.filter_by(slug=slug, activo=True).first_or_404()
    return render_template("store/product.html", product=product)

@store_bp.get("/guias")
def guides():
    return render_template("store/guides.html", guides=Guide.query.filter_by(publicado=True).all())


@store_bp.get("/avisos")
def notices():
    items = Notice.query.filter_by(publicado=True).order_by(Notice.orden, Notice.id).all()
    return render_template("store/notices.html", notices=items)


@store_bp.get("/avisos/<slug>")
def notice(slug):
    item = Notice.query.filter_by(slug=slug, publicado=True).first_or_404()
    others = Notice.query.filter(Notice.publicado.is_(True), Notice.id != item.id).order_by(Notice.orden, Notice.id).all()
    return render_template("store/notice.html", notice=item, others=others)


@store_bp.get("/privacidad")
def privacy():
    return redirect(url_for("store.notice", slug="privacidad"))
