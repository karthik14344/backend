import os
from flask import Flask, jsonify, request
from flask_cors import CORS
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
from bson.json_util import dumps, loads
from bson import ObjectId
import json
from datetime import datetime

# --- Flask App Configuration ---
app = Flask(__name__)
CORS(app)  # Enable CORS for all routes

# --- MongoDB Connection ---
MONGODB_URI = os.environ.get('MONGODB_URI', "URL")
DATABASE_NAME = "productdb"
COLLECTION_NAME = "products"

def get_db_connection():
    """Establish connection to MongoDB"""
    try:
        client = MongoClient(MONGODB_URI, serverSelectionTimeoutMS=5000)
        # Test the connection
        client.admin.command('ismaster')
        print("Successfully connected to MongoDB.")
        return client
    except (ConnectionFailure, ServerSelectionTimeoutError) as e:
        print(f"Failed to connect to MongoDB: {e}")
        return None

# Get global client instance
mongo_client = get_db_connection()
if mongo_client:
    db = mongo_client[DATABASE_NAME]
    collection = db[COLLECTION_NAME]
else:
    print("Warning: MongoDB connection failed")

# --- Helper Functions ---
def serialize_document(doc):
    """Convert MongoDB document to JSON-serializable format"""
    if doc is None:
        return None
    
    # Convert ObjectId to string
    if '_id' in doc:
        if isinstance(doc['_id'], ObjectId):
            doc['_id'] = {'$oid': str(doc['_id'])}
    
    # Convert datetime objects
    for key, value in doc.items():
        if isinstance(value, datetime):
            doc[key] = value.isoformat()
        elif isinstance(value, dict):
            doc[key] = serialize_document(value)
        elif isinstance(value, list):
            doc[key] = [serialize_document(item) if isinstance(item, dict) else item for item in value]
    
    return doc

# --- API Endpoints ---

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    try:
        if mongo_client:
            # Test database connection
            mongo_client.admin.command('ismaster')
            db_status = "connected"
        else:
            db_status = "disconnected"
        
        return jsonify({
            "status": "healthy",
            "database": db_status,
            "timestamp": datetime.now().isoformat()
        }), 200
    except Exception as e:
        return jsonify({
            "status": "unhealthy",
            "error": str(e),
            "timestamp": datetime.now().isoformat()
        }), 500

@app.route('/api/data', methods=['GET'])
def get_all_data():
    """Retrieve all products from MongoDB"""
    if not mongo_client:
        return jsonify({"error": "Database connection failed"}), 500
    
    try:
        # Get query parameters
        limit = request.args.get('limit', type=int)
        skip = request.args.get('skip', type=int, default=0)
        
        # Build the query
        query = {}
        
        # Optional filtering by status
        status = request.args.get('status')
        if status:
            query['status'] = status
            
        # Optional filtering by compliance status
        compliance_status = request.args.get('compliance_status')
        if compliance_status:
            query['compliance.status'] = compliance_status
        
        # Execute query
        cursor = collection.find(query).skip(skip)
        if limit:
            cursor = cursor.limit(limit)
            
        documents = list(cursor)
        
        # Serialize documents
        serialized_docs = [serialize_document(doc) for doc in documents]
        
        print(f"Retrieved {len(serialized_docs)} documents from MongoDB")
        
        return jsonify(serialized_docs), 200
        
    except Exception as e:
        print(f"Error retrieving data: {e}")
        return jsonify({"error": f"Failed to retrieve data: {str(e)}"}), 500

@app.route('/api/data', methods=['POST'])
def add_new_data():
    """Add a new product to MongoDB"""
    if not mongo_client:
        return jsonify({"error": "Database connection failed"}), 500
    
    try:
        new_document = request.get_json()
        if not new_document:
            return jsonify({"error": "No JSON data provided"}), 400
        
        # Add timestamps if not present
        if 'created_at' not in new_document:
            new_document['created_at'] = datetime.now()
        if 'updated_at' not in new_document:
            new_document['updated_at'] = datetime.now()
            
        # Insert the document
        result = collection.insert_one(new_document)
        
        return jsonify({
            "message": "Product added successfully",
            "id": str(result.inserted_id)
        }), 201
        
    except Exception as e:
        print(f"Error adding data: {e}")
        return jsonify({"error": f"Failed to add data: {str(e)}"}), 500

@app.route('/api/data/<product_id>', methods=['GET'])
def get_product_by_id(product_id):
    """Get a specific product by ID"""
    if not mongo_client:
        return jsonify({"error": "Database connection failed"}), 500
    
    try:
        # Convert string ID to ObjectId
        object_id = ObjectId(product_id)
        document = collection.find_one({"_id": object_id})
        
        if not document:
            return jsonify({"error": "Product not found"}), 404
            
        serialized_doc = serialize_document(document)
        return jsonify(serialized_doc), 200
        
    except Exception as e:
        print(f"Error retrieving product: {e}")
        return jsonify({"error": f"Failed to retrieve product: {str(e)}"}), 500

@app.route('/api/data/<product_id>', methods=['PUT'])
def update_product(product_id):
    """Update a specific product by ID"""
    if not mongo_client:
        return jsonify({"error": "Database connection failed"}), 500
    
    try:
        update_data = request.get_json()
        if not update_data:
            return jsonify({"error": "No JSON data provided"}), 400
        
        # Add updated timestamp
        update_data['updated_at'] = datetime.now()
        
        # Convert string ID to ObjectId
        object_id = ObjectId(product_id)
        
        result = collection.update_one(
            {"_id": object_id},
            {"$set": update_data}
        )
        
        if result.matched_count == 0:
            return jsonify({"error": "Product not found"}), 404
            
        return jsonify({
            "message": "Product updated successfully",
            "modified_count": result.modified_count
        }), 200
        
    except Exception as e:
        print(f"Error updating product: {e}")
        return jsonify({"error": f"Failed to update product: {str(e)}"}), 500

@app.route('/api/data/<product_id>', methods=['DELETE'])
def delete_product(product_id):
    """Delete a specific product by ID"""
    if not mongo_client:
        return jsonify({"error": "Database connection failed"}), 500
    
    try:
        # Convert string ID to ObjectId
        object_id = ObjectId(product_id)
        
        result = collection.delete_one({"_id": object_id})
        
        if result.deleted_count == 0:
            return jsonify({"error": "Product not found"}), 404
            
        return jsonify({
            "message": "Product deleted successfully"
        }), 200
        
    except Exception as e:
        print(f"Error deleting product: {e}")
        return jsonify({"error": f"Failed to delete product: {str(e)}"}), 500

@app.route('/api/data/clear', methods=['DELETE'])
def clear_all_data():
    """Delete all products from MongoDB"""
    if not mongo_client:
        return jsonify({"error": "Database connection failed"}), 500
    
    try:
        result = collection.delete_many({})
        
        return jsonify({
            "message": f"All products cleared successfully",
            "deleted_count": result.deleted_count
        }), 200
        
    except Exception as e:
        print(f"Error clearing data: {e}")
        return jsonify({"error": f"Failed to clear data: {str(e)}"}), 500

@app.route('/api/stats', methods=['GET'])
def get_stats():
    """Get database statistics"""
    if not mongo_client:
        return jsonify({"error": "Database connection failed"}), 500
    
    try:
        total_count = collection.count_documents({})
        compliant_count = collection.count_documents({"compliance.status": "compliant"})
        non_compliant_count = collection.count_documents({"compliance.status": "non-compliant"})
        
        # Calculate average compliance score
        pipeline = [
            {"$match": {"compliance.score": {"$exists": True, "$ne": None}}},
            {"$group": {"_id": None, "avg_score": {"$avg": "$compliance.score"}}}
        ]
        avg_result = list(collection.aggregate(pipeline))
        avg_score = avg_result[0]["avg_score"] if avg_result else 0
        
        return jsonify({
            "total_products": total_count,
            "compliant": compliant_count,
            "non_compliant": non_compliant_count,
            "average_score": round(avg_score, 2),
            "timestamp": datetime.now().isoformat()
        }), 200
        
    except Exception as e:
        print(f"Error getting stats: {e}")
        return jsonify({"error": f"Failed to get stats: {str(e)}"}), 500

@app.route('/api/compliance/run/<product_id>', methods=['POST'])
def run_compliance_check(product_id):
    """Run compliance check for a specific product"""
    if not mongo_client:
        return jsonify({"error": "Database connection failed"}), 500
    
    try:
        # Convert string ID to ObjectId
        object_id = ObjectId(product_id)
        
        # Get the product
        product = collection.find_one({"_id": object_id})
        if not product:
            return jsonify({"error": "Product not found"}), 404
        
        # Simulate compliance check (you would replace this with actual logic)
        compliance_result = {
            "score": 75,  # This would be calculated based on actual analysis
            "status": "compliant" if 75 >= 80 else "non-compliant",
            "violations": [],  # This would contain actual violations found
            "reasoning": "Automated compliance check completed",
            "analysis_timestamp": datetime.now()
        }
        
        # Update the product with compliance results
        collection.update_one(
            {"_id": object_id},
            {
                "$set": {
                    "compliance": compliance_result,
                    "updated_at": datetime.now()
                }
            }
        )
        
        return jsonify({
            "message": "Compliance check completed",
            "result": compliance_result
        }), 200
        
    except Exception as e:
        print(f"Error running compliance check: {e}")
        return jsonify({"error": f"Failed to run compliance check: {str(e)}"}), 500

# --- Error Handlers ---
@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "Endpoint not found"}), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({"error": "Internal server error"}), 500

@app.errorhandler(400)
def bad_request(error):
    return jsonify({"error": "Bad request"}), 400

# --- Main Entry Point ---
if __name__ == '__main__':
    print("Starting CompliScan API...")
    print(f"MongoDB URI: {MONGODB_URI[:50]}...")
    print(f"Database: {DATABASE_NAME}")
    print(f"Collection: {COLLECTION_NAME}")
    app.run(debug=True, host='0.0.0.0', port=5000)
