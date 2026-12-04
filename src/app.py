
import os
from pathlib import Path
from datetime import datetime
from decimal import Decimal, InvalidOperation

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy


# =====================================================
# 1. CONFIGURACION DE LA APLICACION
# =====================================================

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

app = Flask(__name__)
CORS(app)

usuario = os.getenv("DB_USER", "root")
password = os.getenv("DB_PASSWORD", "")
servidor = os.getenv("DB_HOST", "localhost")
puerto = os.getenv("DB_PORT", "3306")
base_datos = os.getenv("DB_NAME", "praxenvios_db")

app.config["SQLALCHEMY_DATABASE_URI"] = (
    f"mysql+pymysql://{usuario}:{password}@"
    f"{servidor}:{puerto}/{base_datos}"
)

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


# =====================================================
# 2. MODELO DE CATEGORIAS
# =====================================================

class Categoria(db.Model):
    __tablename__ = "categorias"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.String(255))
    active = db.Column(db.Integer)


# =====================================================
# 3. MODELO DE PRODUCTOS
# =====================================================

class Producto(db.Model):
    __tablename__ = "productos"

    id = db.Column(db.Integer, primary_key=True)
    categoria_id = db.Column(db.Integer, nullable=False)
    nombre = db.Column(db.String(150), nullable=False)
    descripcion = db.Column(db.Text)
    precio = db.Column(db.Numeric(12, 2), nullable=False)
    stock = db.Column(db.Integer, nullable=False)
    activo = db.Column(db.Boolean, nullable=False)
    imagen = db.Column(db.String(255), nullable=True)


# =====================================================
# 4. MODELO DE PEDIDOS
# =====================================================

class Pedido(db.Model):
    __tablename__ = "pedidos"

    id = db.Column(db.Integer, primary_key=True)
    cliente_nombre = db.Column(db.String(150), nullable=False)
    cliente_email = db.Column(db.String(150), nullable=True)
    fecha = db.Column(db.DateTime, default=datetime.utcnow)
    total = db.Column(db.Numeric(12, 2), nullable=False)
    estado = db.Column(db.String(30), nullable=False)

    detalles = db.relationship(
        "DetallePedido",
        back_populates="pedido",
        cascade="all, delete-orphan"
    )


# =====================================================
# 5. MODELO DE DETALLES DEL PEDIDO
# =====================================================

class DetallePedido(db.Model):
    __tablename__ = "detalle_pedido"

    id = db.Column(db.Integer, primary_key=True)

    pedido_id = db.Column(
        db.Integer,
        db.ForeignKey("pedidos.id"),
        nullable=False
    )

    producto_id = db.Column(
        db.Integer,
        db.ForeignKey("productos.id"),
        nullable=False
    )

    cantidad = db.Column(db.Integer, nullable=False)
    precio_unitario = db.Column(db.Numeric(12, 2), nullable=False)
    subtotal = db.Column(db.Numeric(12, 2), nullable=False)

    pedido = db.relationship(
        "Pedido",
        back_populates="detalles"
    )

    producto = db.relationship("Producto")


# =====================================================
# 6. RUTA PRINCIPAL
# =====================================================

@app.route("/")
def inicio():
    return jsonify({
        "mensaje": "Bienvenido al backend de PRAXENVIOS"
    })


# =====================================================
# 7. CONSULTAR CATEGORIAS
# =====================================================

@app.route("/api/categorias", methods=["GET"])
def consultar_categorias():

    categorias = db.session.execute(
        db.select(Categoria).order_by(Categoria.id)
    ).scalars().all()

    resultado = []

    for categoria in categorias:
        resultado.append({
            "id": categoria.id,
            "nombre": categoria.name,
            "descripcion": categoria.description,
            "activo": categoria.active
        })

    return jsonify(resultado)


# =====================================================
# 8. CONSULTAR PRODUCTOS
# =====================================================

@app.route("/api/productos", methods=["GET"])
def consultar_productos():

    productos = db.session.execute(
        db.select(Producto).order_by(Producto.id)
    ).scalars().all()

    resultado = []

    for producto in productos:
        resultado.append({
            "id": producto.id,
            "categoria_id": producto.categoria_id,
            "nombre": producto.nombre,
            "descripcion": producto.descripcion,
            "precio": float(producto.precio),
            "stock": producto.stock,
            "activo": producto.activo,
            "imagen": producto.imagen
        })

    return jsonify(resultado)


# =====================================================
# 9. REGISTRAR PRODUCTOS
# =====================================================

@app.route("/api/productos", methods=["POST"])
def registrar_producto():

    datos = request.get_json()

    if not datos:
        return jsonify({
            "error": "No se recibieron datos"
        }), 400

    try:
        nuevo_producto = Producto(
            categoria_id=datos.get("categoria_id"),
            nombre=datos.get("nombre"),
            descripcion=datos.get("descripcion"),
            precio=datos.get("precio"),
            stock=datos.get("stock", 0),
            activo=datos.get("activo", True),
            imagen=datos.get("imagen")
        )

        db.session.add(nuevo_producto)
        db.session.commit()

        return jsonify({
            "mensaje": "Producto registrado correctamente",
            "id": nuevo_producto.id
        }), 201

    except Exception as error:
        db.session.rollback()

        return jsonify({
            "error": str(error)
        }), 500


# =====================================================
# 10. REGISTRAR UNA COMPRA Y DESCONTAR INVENTARIO
# =====================================================

@app.route("/api/pedidos", methods=["POST"])
def registrar_pedido():

    datos = request.get_json()

    if not datos:
        return jsonify({
            "error": "No se recibieron datos"
        }), 400

    cliente_nombre = datos.get("cliente_nombre")
    cliente_email = datos.get("cliente_email")
    items = datos.get("items")

    if not cliente_nombre or not isinstance(cliente_nombre, str):
        return jsonify({
            "error": "Debe indicar el nombre del cliente"
        }), 400

    if not isinstance(items, list) or not items:
        return jsonify({
            "error": "El pedido debe contener productos"
        }), 400

    try:
        # Consolidar productos repetidos en el carrito
        cantidades = {}

        for item in items:
            producto_id = int(item.get("producto_id"))
            cantidad = int(item.get("cantidad"))

            if cantidad <= 0:
                return jsonify({
                    "error": "Las cantidades deben ser mayores que cero"
                }), 400

            cantidades[producto_id] = (
                cantidades.get(producto_id, 0) + cantidad
            )

        # Consultar y bloquear los productos durante la compra
        productos = db.session.execute(
            db.select(Producto)
            .where(Producto.id.in_(list(cantidades.keys())))
            .with_for_update()
        ).scalars().all()

        productos_por_id = {
            producto.id: producto for producto in productos
        }

        # Validar existencia, estado y stock
        for producto_id, cantidad in cantidades.items():

            producto = productos_por_id.get(producto_id)

            if producto is None:
                db.session.rollback()
                return jsonify({
                    "error": f"El producto {producto_id} no existe"
                }), 404

            if not producto.activo:
                db.session.rollback()
                return jsonify({
                    "error": f"El producto {producto.nombre} no está activo"
                }), 400

            if producto.stock < cantidad:
                db.session.rollback()
                return jsonify({
                    "error": (
                        f"Stock insuficiente para {producto.nombre}. "
                        f"Disponible: {producto.stock}"
                    )
                }), 400

        # Calcular el total
        total = Decimal("0.00")

        for producto_id, cantidad in cantidades.items():
            producto = productos_por_id[producto_id]
            total += Decimal(str(producto.precio)) * cantidad

        # Crear el pedido
        nuevo_pedido = Pedido(
            cliente_nombre=cliente_nombre,
            cliente_email=cliente_email,
            total=total,
            estado="confirmado"
        )

        db.session.add(nuevo_pedido)
        db.session.flush()

        # Registrar detalles y descontar inventario
        for producto_id, cantidad in cantidades.items():

            producto = productos_por_id[producto_id]

            precio = Decimal(str(producto.precio))
            subtotal = precio * cantidad

            detalle = DetallePedido(
                pedido_id=nuevo_pedido.id,
                producto_id=producto.id,
                cantidad=cantidad,
                precio_unitario=precio,
                subtotal=subtotal
            )

            db.session.add(detalle)

            # Descontar stock al confirmar la compra
            producto.stock -= cantidad

        # Guardar pedido, detalles e inventario en una transacción
        db.session.commit()

        return jsonify({
            "mensaje": "Compra registrada correctamente",
            "pedido_id": nuevo_pedido.id,
            "cliente": nuevo_pedido.cliente_nombre,
            "total": float(nuevo_pedido.total),
            "estado": nuevo_pedido.estado,
            "inventario_actualizado": True
        }), 201

    except (ValueError, TypeError, InvalidOperation):
        db.session.rollback()

        return jsonify({
            "error": "Los datos del pedido tienen un formato inválido"
        }), 400

    except Exception as error:
        db.session.rollback()

        return jsonify({
            "error": "No se pudo registrar el pedido",
            "detalle": str(error)
        }), 500


# =====================================================
# 11. CONSULTAR PEDIDOS
# =====================================================

@app.route("/api/pedidos", methods=["GET"])
def consultar_pedidos():

    pedidos = db.session.execute(
        db.select(Pedido).order_by(Pedido.id.desc())
    ).scalars().all()

    resultado = []

    for pedido in pedidos:
        resultado.append({
            "id": pedido.id,
            "cliente_nombre": pedido.cliente_nombre,
            "cliente_email": pedido.cliente_email,
            "fecha": pedido.fecha.isoformat() if pedido.fecha else None,
            "total": float(pedido.total),
            "estado": pedido.estado
        })

    return jsonify(resultado)


# =====================================================
# 12. CONSULTAR UN PEDIDO CON SUS DETALLES
# =====================================================

@app.route("/api/pedidos/<int:pedido_id>", methods=["GET"])
def consultar_pedido(pedido_id):

    pedido = db.session.get(Pedido, pedido_id)

    if pedido is None:
        return jsonify({
            "error": "Pedido no encontrado"
        }), 404

    detalles = []

    for detalle in pedido.detalles:
        detalles.append({
            "producto_id": detalle.producto_id,
            "producto": detalle.producto.nombre,
            "cantidad": detalle.cantidad,
            "precio_unitario": float(detalle.precio_unitario),
            "subtotal": float(detalle.subtotal)
        })

    return jsonify({
        "id": pedido.id,
        "cliente_nombre": pedido.cliente_nombre,
        "cliente_email": pedido.cliente_email,
        "fecha": pedido.fecha.isoformat() if pedido.fecha else None,
        "total": float(pedido.total),
        "estado": pedido.estado,
        "detalles": detalles
    })


# =====================================================
# 13. INICIAR SERVIDOR
# =====================================================

if __name__ == "__main__":

    # Crear solamente las tablas que todavía no existan
    with app.app_context():
        db.create_all()

    app.run(debug=True, port=5000)
    
