"""
FastAPI Backend Application
Production-grade Python backend with async support, caching, and monitoring
"""

from fastapi import FastAPI, HTTPException, Depends, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, validator
from typing import Optional, List, Dict
from datetime import datetime, timedelta
import asyncpg
import redis.asyncio as redis
import uvicorn
import os
import json
import logging
from prometheus_fastapi_instrumentator import Instrumentator
from contextlib import asynccontextmanager
import hashlib

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Environment variables
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:pass@postgres:5432/appdb")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379")
ENVIRONMENT = os.getenv("ENVIRONMENT", "production")

# Global connections
db_pool = None
redis_client = None

# Pydantic Models
class HealthCheck(BaseModel):
    status: str
    environment: str
    timestamp: datetime
    database: str
    cache: str

class User(BaseModel):
    id: Optional[int] = None
    username: str = Field(..., min_length=3, max_length=50)
    email: str = Field(..., regex=r'^[\w\.-]+@[\w\.-]+\.\w+$')
    full_name: str = Field(..., min_length=1, max_length=100)
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    @validator('username')
    def username_alphanumeric(cls, v):
        assert v.replace('_', '').isalnum(), 'Username must be alphanumeric'
        return v

class Product(BaseModel):
    id: Optional[int] = None
    name: str = Field(..., min_length=1, max_length=200)
    description: str = Field(..., max_length=1000)
    price: float = Field(..., gt=0)
    stock_quantity: int = Field(..., ge=0)
    category: str = Field(..., min_length=1, max_length=50)
    image_url: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

class Order(BaseModel):
    id: Optional[int] = None
    user_id: int
    products: List[Dict[str, int]]  # [{"product_id": 1, "quantity": 2}]
    total_amount: Optional[float] = None
    status: str = Field(default="pending")
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

class Analytics(BaseModel):
    total_users: int
    total_products: int
    total_orders: int
    revenue_today: float
    revenue_month: float
    top_products: List[Dict]
    recent_orders: List[Dict]

# Lifespan context manager for startup/shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    global db_pool, redis_client

    logger.info("Connecting to PostgreSQL...")
    db_pool = await asyncpg.create_pool(
        DATABASE_URL,
        min_size=10,
        max_size=20,
        command_timeout=60
    )

    logger.info("Connecting to Redis...")
    redis_client = await redis.from_url(
        REDIS_URL,
        encoding="utf-8",
        decode_responses=True
    )

    logger.info("Creating database tables if not exist...")
    async with db_pool.acquire() as conn:
        await conn.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username VARCHAR(50) UNIQUE NOT NULL,
                email VARCHAR(255) UNIQUE NOT NULL,
                full_name VARCHAR(100) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        await conn.execute('''
            CREATE TABLE IF NOT EXISTS products (
                id SERIAL PRIMARY KEY,
                name VARCHAR(200) NOT NULL,
                description TEXT,
                price DECIMAL(10,2) NOT NULL,
                stock_quantity INTEGER NOT NULL DEFAULT 0,
                category VARCHAR(50),
                image_url TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        await conn.execute('''
            CREATE TABLE IF NOT EXISTS orders (
                id SERIAL PRIMARY KEY,
                user_id INTEGER REFERENCES users(id),
                products JSONB NOT NULL,
                total_amount DECIMAL(10,2),
                status VARCHAR(20) DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Create indexes for performance
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_users_email ON users(email)')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_products_category ON products(category)')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_orders_user_id ON orders(user_id)')
        await conn.execute('CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)')

    logger.info("Application startup complete!")

    yield

    # Shutdown
    logger.info("Shutting down connections...")
    await db_pool.close()
    await redis_client.close()

# Create FastAPI app
app = FastAPI(
    title="E-Commerce Backend API",
    description="Production-grade backend for GitOps EKS project",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan
)

# Add middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)

# Prometheus metrics
instrumentator = Instrumentator()
instrumentator.instrument(app).expose(app)

# Cache decorator
def cache_key(*args, **kwargs):
    """Generate cache key from function arguments"""
    key_parts = [str(arg) for arg in args]
    key_parts.extend([f"{k}:{v}" for k, v in sorted(kwargs.items())])
    key_str = ":".join(key_parts)
    return hashlib.md5(key_str.encode()).hexdigest()

async def get_cached_or_fetch(key: str, fetch_func, ttl: int = 300):
    """Get from cache or fetch from database"""
    cached = await redis_client.get(key)
    if cached:
        return json.loads(cached)

    result = await fetch_func()
    await redis_client.setex(key, ttl, json.dumps(result, default=str))
    return result

# Health check endpoints
@app.get("/", tags=["Health"])
@app.get("/health", response_model=HealthCheck, tags=["Health"])
async def health_check():
    """Health check endpoint for Kubernetes probes"""
    db_status = "healthy"
    cache_status = "healthy"

    try:
        async with db_pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"
        logger.error(f"Database health check failed: {e}")

    try:
        await redis_client.ping()
    except Exception as e:
        cache_status = f"unhealthy: {str(e)}"
        logger.error(f"Cache health check failed: {e}")

    return HealthCheck(
        status="healthy" if db_status == "healthy" and cache_status == "healthy" else "degraded",
        environment=ENVIRONMENT,
        timestamp=datetime.utcnow(),
        database=db_status,
        cache=cache_status
    )

@app.get("/ready", tags=["Health"])
async def readiness_check():
    """Readiness probe for Kubernetes"""
    try:
        async with db_pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        await redis_client.ping()
        return {"status": "ready"}
    except Exception as e:
        raise HTTPException(status_code=503, detail="Service not ready")

# User endpoints
@app.get("/api/users", response_model=List[User], tags=["Users"])
async def get_users(skip: int = 0, limit: int = 100):
    """Get all users with pagination"""
    cache_key = f"users:{skip}:{limit}"

    async def fetch():
        async with db_pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM users ORDER BY created_at DESC LIMIT $1 OFFSET $2",
                limit, skip
            )
            return [dict(row) for row in rows]

    users = await get_cached_or_fetch(cache_key, fetch, ttl=60)
    return users

@app.post("/api/users", response_model=User, tags=["Users"])
async def create_user(user: User, background_tasks: BackgroundTasks):
    """Create a new user"""
    async with db_pool.acquire() as conn:
        try:
            row = await conn.fetchrow(
                """
                INSERT INTO users (username, email, full_name)
                VALUES ($1, $2, $3)
                RETURNING *
                """,
                user.username, user.email, user.full_name
            )

            # Invalidate cache
            await redis_client.delete("users:*")

            # Background task for analytics
            background_tasks.add_task(update_analytics, "user_created", dict(row))

            return dict(row)
        except asyncpg.UniqueViolationError:
            raise HTTPException(status_code=400, detail="User already exists")

# Product endpoints
@app.get("/api/products", response_model=List[Product], tags=["Products"])
async def get_products(
    category: Optional[str] = None,
    skip: int = 0,
    limit: int = 100
):
    """Get products with optional category filter"""
    cache_key = f"products:{category}:{skip}:{limit}"

    async def fetch():
        async with db_pool.acquire() as conn:
            if category:
                rows = await conn.fetch(
                    """
                    SELECT * FROM products
                    WHERE category = $1
                    ORDER BY created_at DESC
                    LIMIT $2 OFFSET $3
                    """,
                    category, limit, skip
                )
            else:
                rows = await conn.fetch(
                    "SELECT * FROM products ORDER BY created_at DESC LIMIT $1 OFFSET $2",
                    limit, skip
                )
            return [dict(row) for row in rows]

    products = await get_cached_or_fetch(cache_key, fetch, ttl=120)
    return products

@app.post("/api/products", response_model=Product, tags=["Products"])
async def create_product(product: Product):
    """Create a new product"""
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO products (name, description, price, stock_quantity, category, image_url)
            VALUES ($1, $2, $3, $4, $5, $6)
            RETURNING *
            """,
            product.name, product.description, product.price,
            product.stock_quantity, product.category, product.image_url
        )

        # Invalidate cache
        await redis_client.delete("products:*")

        return dict(row)

@app.put("/api/products/{product_id}", response_model=Product, tags=["Products"])
async def update_product(product_id: int, product: Product):
    """Update product details"""
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE products
            SET name = $1, description = $2, price = $3,
                stock_quantity = $4, category = $5, image_url = $6,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = $7
            RETURNING *
            """,
            product.name, product.description, product.price,
            product.stock_quantity, product.category, product.image_url,
            product_id
        )

        if not row:
            raise HTTPException(status_code=404, detail="Product not found")

        # Invalidate cache
        await redis_client.delete("products:*")

        return dict(row)

# Order endpoints
@app.get("/api/orders", response_model=List[Order], tags=["Orders"])
async def get_orders(
    user_id: Optional[int] = None,
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 100
):
    """Get orders with optional filters"""
    async with db_pool.acquire() as conn:
        query = "SELECT * FROM orders WHERE 1=1"
        params = []
        param_count = 0

        if user_id:
            param_count += 1
            query += f" AND user_id = ${param_count}"
            params.append(user_id)

        if status:
            param_count += 1
            query += f" AND status = ${param_count}"
            params.append(status)

        param_count += 1
        query += f" ORDER BY created_at DESC LIMIT ${param_count}"
        params.append(limit)

        param_count += 1
        query += f" OFFSET ${param_count}"
        params.append(skip)

        rows = await conn.fetch(query, *params)
        return [dict(row) for row in rows]

@app.post("/api/orders", response_model=Order, tags=["Orders"])
async def create_order(order: Order, background_tasks: BackgroundTasks):
    """Create a new order"""
    async with db_pool.acquire() as conn:
        # Calculate total amount
        total = 0
        for item in order.products:
            product = await conn.fetchrow(
                "SELECT price FROM products WHERE id = $1",
                item["product_id"]
            )
            if product:
                total += product["price"] * item["quantity"]

        # Create order
        row = await conn.fetchrow(
            """
            INSERT INTO orders (user_id, products, total_amount, status)
            VALUES ($1, $2, $3, $4)
            RETURNING *
            """,
            order.user_id, json.dumps(order.products), total, order.status
        )

        # Update product stock in background
        background_tasks.add_task(update_product_stock, order.products)

        return dict(row)

# Analytics endpoint
@app.get("/api/analytics", response_model=Analytics, tags=["Analytics"])
async def get_analytics():
    """Get analytics dashboard data"""
    cache_key = "analytics:dashboard"

    async def fetch():
        async with db_pool.acquire() as conn:
            # Get counts
            total_users = await conn.fetchval("SELECT COUNT(*) FROM users")
            total_products = await conn.fetchval("SELECT COUNT(*) FROM products")
            total_orders = await conn.fetchval("SELECT COUNT(*) FROM orders")

            # Get revenue
            today = datetime.utcnow().date()
            revenue_today = await conn.fetchval(
                """
                SELECT COALESCE(SUM(total_amount), 0) FROM orders
                WHERE DATE(created_at) = $1
                """,
                today
            )

            first_day_of_month = today.replace(day=1)
            revenue_month = await conn.fetchval(
                """
                SELECT COALESCE(SUM(total_amount), 0) FROM orders
                WHERE created_at >= $1
                """,
                first_day_of_month
            )

            # Get top products
            top_products = await conn.fetch(
                """
                SELECT p.id, p.name, COUNT(o.id) as order_count
                FROM products p
                JOIN orders o ON o.products::jsonb @> jsonb_build_array(jsonb_build_object('product_id', p.id))
                GROUP BY p.id, p.name
                ORDER BY order_count DESC
                LIMIT 5
                """
            )

            # Get recent orders
            recent_orders = await conn.fetch(
                """
                SELECT o.*, u.username, u.email
                FROM orders o
                JOIN users u ON o.user_id = u.id
                ORDER BY o.created_at DESC
                LIMIT 10
                """
            )

            return {
                "total_users": total_users,
                "total_products": total_products,
                "total_orders": total_orders,
                "revenue_today": float(revenue_today),
                "revenue_month": float(revenue_month),
                "top_products": [dict(row) for row in top_products],
                "recent_orders": [dict(row) for row in recent_orders]
            }

    analytics = await get_cached_or_fetch(cache_key, fetch, ttl=30)
    return analytics

# Background tasks
async def update_analytics(event_type: str, data: dict):
    """Update analytics in background"""
    try:
        await redis_client.lpush(f"analytics:{event_type}", json.dumps(data, default=str))
        await redis_client.ltrim(f"analytics:{event_type}", 0, 999)
    except Exception as e:
        logger.error(f"Failed to update analytics: {e}")

async def update_product_stock(products: List[Dict]):
    """Update product stock after order"""
    try:
        async with db_pool.acquire() as conn:
            for item in products:
                await conn.execute(
                    """
                    UPDATE products
                    SET stock_quantity = stock_quantity - $1
                    WHERE id = $2 AND stock_quantity >= $1
                    """,
                    item["quantity"], item["product_id"]
                )
    except Exception as e:
        logger.error(f"Failed to update product stock: {e}")

# Exception handlers
@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    logger.error(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}
    )

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info"
    )