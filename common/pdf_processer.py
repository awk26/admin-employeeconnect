import os
import re
import fitz  # PyMuPDF
from PIL import Image
import google.generativeai as genai
import chromadb
from chromadb.config import Settings
import hashlib
import json
from pathlib import Path
from typing import Dict, List, Tuple
from dotenv import load_dotenv
load_dotenv()


class PDFProcessor:
    def __init__(self, pdf_folder_path, chroma_db_path="./chroma_db"):
        self.pdf_folder = Path(pdf_folder_path)
        self.chroma_client = chromadb.PersistentClient(path=chroma_db_path)
        
        # Create two collections: one for chunks, one for full PDFs
        self.chunk_collection = self.chroma_client.get_or_create_collection(
            name="pdf_chunks",
            metadata={"hnsw:space": "cosine"}
        )
        
        self.pdf_collection = self.chroma_client.get_or_create_collection(
            name="pdf_documents_full",
            metadata={"hnsw:space": "cosine"}
        )
        
        genai.configure(api_key=os.getenv("GOOGLE_API_KEYS"))
        self.embed_model = "models/gemini-embedding-001"
        
        # Location keywords
        self.location_keywords = ['KICT', 'NSDT', 'HICT', 'TICT', 'MICT', 'VCT', 'DICT']
        
        # Division/Department keywords
        self.division_keywords = ['Heavy HL Division', 'Heavy PF Division', 'Cold Chain']
        
        # Document type keywords
        self.doc_type_keywords = {
            'sop': ['sop', 'sopp', 'standard operating procedure', 'procedure'],
            'policy': ['policy', 'policies', 'hr policy', 'hr policies'],
            'doa': ['doa', 'delegation of authority', 'authority'],
            'guide': ['guideline', 'guide', 'manual'],
            'it': ['it policy', 'information technology', 'cyber', 'security']
        }

    def extract_location_from_filename(self, filename):
        """
        Extract location from filename
        Returns location code if found, None otherwise
        """
        filename_upper = filename.upper()
        
        for location in self.location_keywords:
            pattern = r'(?:^|[_\-\s\.])' + re.escape(location) + r'(?:[_\-\s\.]|$)'
            if re.search(pattern, filename_upper):
                return location
        
        return None
    
    def extract_division_from_filename(self, filename):
        """
        Extract division/department from filename
        Returns division name if found, None otherwise
        """
        for division in self.division_keywords:
            if division.lower() in filename.lower():
                return division
        
        return None
    
    def extract_document_type(self, filename):
        """
        Extract document type from filename
        Returns document type if found, None otherwise
        """
        filename_lower = filename.lower()
        
        for doc_type, keywords in self.doc_type_keywords.items():
            for keyword in keywords:
                if keyword in filename_lower:
                    return doc_type
        
        return None
    
    def categorize_document(self, filename):
        """
        Categorize document into: location-specific, division-specific, or general
        Returns: dict with category and identifier
        """
        location = self.extract_location_from_filename(filename)
        division = self.extract_division_from_filename(filename)
        doc_type = self.extract_document_type(filename)
        
        if location:
            return {
                'category': 'location',
                'identifier': location,
                'type': f'Location: {location}',
                'doc_type': doc_type or 'general'
            }
        elif division:
            return {
                'category': 'division',
                'identifier': division,
                'type': f'Division: {division}',
                'doc_type': doc_type or 'general'
            }
        else:
            return {
                'category': 'general',
                'identifier': 'GENERAL',
                'type': 'General/All Locations',
                'doc_type': doc_type or 'general'
            }

    def is_operations_document(self, filename):
        """
        Check if document is operations-related
        """
        operations_keywords = [
            'operation', 'operations', 'ops', 'procedure', 
            'process', 'workflow', 'sop', 'sopp', 'standard operating'
        ]
        
        filename_lower = filename.lower()
        return any(keyword in filename_lower for keyword in operations_keywords)
        
    def extract_pdf_content(self, pdf_path):
        """
        Extract text, images, and tables from PDF using PyMuPDF
        Returns structured content with page numbers
        """
        doc = fitz.open(pdf_path)
        content = {
            "filename": pdf_path.name,
            "pages": []
        }
        
        for page_num in range(len(doc)):
            page = doc[page_num]
            page_content = {
                "page_number": page_num + 1,
                "text": page.get_text(),
                "images": [],
                "tables": []
            }
            
            # Extract images
            image_list = page.get_images()
            for img_index, img in enumerate(image_list):
                try:
                    xref = img[0]
                    base_image = doc.extract_image(xref)
                    image_bytes = base_image["image"]
                    page_content["images"].append({
                        "index": img_index,
                        "data": image_bytes,
                        "size": len(image_bytes)
                    })
                except Exception as e:
                    print(f"      ⚠️  Could not extract image {img_index}: {e}")
            
            # Extract tables using table detection
            try:
                tables = page.find_tables()
                if tables:
                    for table_idx, table in enumerate(tables):
                        table_data = table.extract()
                        page_content["tables"].append({
                            "index": table_idx,
                            "data": table_data,
                            "rows": len(table_data),
                            "cols": len(table_data[0]) if table_data else 0
                        })
            except Exception as e:
                print(f"      ⚠️  Could not extract tables: {e}")
            
            content["pages"].append(page_content)
        
        doc.close()
        return content
    
    def chunk_content(self, pdf_content, chunk_size=1000, overlap=200):
        """
        Create overlapping chunks from PDF content
        Preserves page numbers and metadata including location/division
        """
        chunks = []
        filename = pdf_content["filename"]
        
        # Categorize document
        doc_info = self.categorize_document(filename)
        is_operations = self.is_operations_document(filename)
        
        for page in pdf_content["pages"]:
            page_num = page["page_number"]
            text = page["text"]
            
            # Chunk text
            words = text.split()
            for i in range(0, len(words), chunk_size - overlap):
                chunk_text = " ".join(words[i:i + chunk_size])
                
                if not chunk_text.strip():
                    continue
                
                chunk = {
                    "text": chunk_text,
                    "filename": filename,
                    "page": page_num,
                    "type": "text",
                    "has_images": len(page["images"]) > 0,
                    "has_tables": len(page["tables"]) > 0,
                    "category": doc_info['category'],
                    "identifier": doc_info['identifier'],
                    "doc_type": doc_info['doc_type'],
                    "is_operations": is_operations,
                    "location": self.extract_location_from_filename(filename),
                    "division": self.extract_division_from_filename(filename),
                    "source_file": filename  # Keep track of source file
                }
                
                # Add table data if present
                if page["tables"]:
                    chunk["table_count"] = len(page["tables"])
                    chunk["tables"] = page["tables"]
                
                chunks.append(chunk)
        
        return chunks
    
    def create_pdf_summary(self, pdf_content):
        """
        Create a comprehensive summary of the entire PDF
        This will be used to pass complete context to LLM
        """
        filename = pdf_content["filename"]
        doc_info = self.categorize_document(filename)
        
        # Combine all text from all pages
        all_text = []
        total_images = 0
        total_tables = 0
        page_summaries = []
        
        for page in pdf_content["pages"]:
            page_num = page["page_number"]
            text = page["text"]
            all_text.append(f"--- PAGE {page_num} ---\n{text}")
            
            total_images += len(page["images"])
            total_tables += len(page["tables"])
            
            page_summaries.append({
                "page": page_num,
                "has_images": len(page["images"]) > 0,
                "has_tables": len(page["tables"]) > 0,
                "table_count": len(page["tables"])
            })
        
        full_text = "\n\n".join(all_text)
        
        summary = {
            "filename": filename,
            "full_text": full_text,
            "location": self.extract_location_from_filename(filename),
            "division": self.extract_division_from_filename(filename),
            "document_type": doc_info['doc_type'],
            "category": doc_info['category'],
            "identifier": doc_info['identifier'],
            "is_operations": self.is_operations_document(filename),
            "total_pages": len(pdf_content["pages"]),
            "total_images": total_images,
            "total_tables": total_tables,
            "page_summaries": page_summaries,
            "has_mixed_content": (total_images > 0 or total_tables > 0)
        }
        
        return summary
    
    def generate_embedding(self, text):
        """Generate embedding using Gemini embedding model"""
        result = genai.embed_content(
            model=self.embed_model,
            content=text[:5000],  # Limit text for embedding
            task_type="retrieval_document"
        )
        return result['embedding']
    
    def is_pdf_already_indexed(self, filename):
        """
        Check if a PDF has already been indexed in ChromaDB.
        Uses the pdf_collection to check by filename metadata.
        """
        try:
            results = self.pdf_collection.get(
                where={"filename": filename},
                limit=1
            )
            return len(results["ids"]) > 0
        except Exception:
            return False

    def sanitize_metadata(self, meta):
        """
        Sanitize a metadata dict so all values are ChromaDB-compatible.
        Replaces None with "" for strings, 0 for ints, False for bools.
        """
        sanitized = {}
        for k, v in meta.items():
            if v is None:
                sanitized[k] = ""
            elif isinstance(v, bool):
                sanitized[k] = bool(v)
            elif isinstance(v, int):
                sanitized[k] = int(v)
            elif isinstance(v, float):
                sanitized[k] = float(v)
            else:
                sanitized[k] = str(v)
        return sanitized

    def index_specific_files(self, filenames: list):
        """
        Process and embed ONLY the specified PDF files.
        Use this when you add new files to the folder and don't want
        to re-process the entire folder.

        Args:
            filenames: List of PDF filenames (not full paths) to process.
                       Files must exist in self.pdf_folder.
                       Example: ["Employment Separation Process.pdf", "New_Policy.pdf"]

        Usage:
            processor = PDFProcessor(
                pdf_folder_path="./All_files",
                chroma_db_path="./chroma_db_new_3"
            )
            processor.index_specific_files([
                "Employment Separation Process.pdf",
                "New_Policy.pdf",
            ])
        """
        print(f"\n{'='*70}")
        print(f"📂 Processing {len(filenames)} specific file(s)...")
        print(f"{'='*70}")

        total_chunks_stored = 0
        total_pdfs_indexed = 0
        skipped = []
        failed = []

        for filename in filenames:
            pdf_path = self.pdf_folder / filename

            print(f"\n📄 File: {filename}")

            # ── Validate file exists ──────────────────────────────────────────
            if not pdf_path.exists():
                print(f"   ❌ File not found in {self.pdf_folder} — skipping.")
                failed.append(filename)
                continue

            # ── Skip if already indexed ───────────────────────────────────────
            if self.is_pdf_already_indexed(filename):
                print(f"   ⏭️  Already indexed in ChromaDB — skipping.")
                print(f"   💡 To re-index, delete it first using delete_file('{filename}')")
                skipped.append(filename)
                continue

            try:
                # Extract content
                pdf_content = self.extract_pdf_content(pdf_path)

                # Create chunks
                chunks = self.chunk_content(pdf_content)
                print(f"   ✂️  Created {len(chunks)} chunks")

                # Full PDF summary
                pdf_summary = self.create_pdf_summary(pdf_content)
                print(f"   📋 Full PDF summary created")

                if chunks:
                    doc_info = {
                        'category': chunks[0].get('category'),
                        'identifier': chunks[0].get('identifier'),
                        'doc_type': chunks[0].get('doc_type'),
                    }
                    print(f"   🏷️  Category : {doc_info['category'].upper()}")
                    print(f"   📍 Identifier: {doc_info['identifier']}")
                    print(f"   📄 Doc Type  : {doc_info['doc_type']}")

                # ── Build and store chunks ────────────────────────────────────
                chunk_documents, chunk_embeddings, chunk_metadatas, chunk_ids = [], [], [], []

                for chunk_idx, chunk in enumerate(chunks):
                    embedding = self.generate_embedding(chunk["text"])
                    chunk_id = hashlib.md5(
                        f"{chunk['filename']}-{chunk['page']}-{chunk_idx}".encode()
                    ).hexdigest()

                    chunk_documents.append(chunk["text"])
                    chunk_embeddings.append(embedding)
                    chunk_metadatas.append(self.sanitize_metadata({
                        "filename": chunk["filename"],
                        "page": chunk["page"],
                        "type": chunk["type"],
                        "has_images": chunk["has_images"],
                        "has_tables": chunk["has_tables"],
                        "category": chunk["category"],
                        "identifier": chunk["identifier"],
                        "doc_type": chunk["doc_type"],
                        "is_operations": chunk["is_operations"],
                        "location": chunk.get("location"),
                        "division": chunk.get("division"),
                        "source_file": chunk["source_file"]
                    }))
                    chunk_ids.append(chunk_id)

                batch_size = 100
                print(f"   💾 Storing {len(chunk_documents)} chunks in ChromaDB...")
                for i in range(0, len(chunk_documents), batch_size):
                    self.chunk_collection.add(
                        documents=chunk_documents[i:i+batch_size],
                        embeddings=chunk_embeddings[i:i+batch_size],
                        metadatas=chunk_metadatas[i:i+batch_size],
                        ids=chunk_ids[i:i+batch_size]
                    )
                total_chunks_stored += len(chunk_documents)

                # ── Build and store full PDF summary ──────────────────────────
                pdf_id = hashlib.md5(f"{pdf_summary['filename']}-full".encode()).hexdigest()
                pdf_embedding = self.generate_embedding(pdf_summary["full_text"][:5000])

                self.pdf_collection.add(
                    documents=[pdf_summary["full_text"]],
                    embeddings=[pdf_embedding],
                    metadatas=[self.sanitize_metadata({
                        "filename": pdf_summary["filename"],
                        "location": pdf_summary.get("location"),
                        "division": pdf_summary.get("division"),
                        "document_type": pdf_summary["document_type"],
                        "category": pdf_summary["category"],
                        "identifier": pdf_summary["identifier"],
                        "is_operations": pdf_summary["is_operations"],
                        "total_pages": pdf_summary["total_pages"],
                        "total_images": pdf_summary["total_images"],
                        "total_tables": pdf_summary["total_tables"],
                        "has_mixed_content": pdf_summary["has_mixed_content"],
                        "page_summaries": json.dumps(pdf_summary["page_summaries"])
                    })],
                    ids=[pdf_id]
                )
                total_pdfs_indexed += 1
                print(f"   ✅ Indexed successfully")

            except Exception as e:
                print(f"   ❌ Error processing {filename}: {e}")
                import traceback
                traceback.print_exc()
                failed.append(filename)

        # ── Summary ───────────────────────────────────────────────────────────
        print(f"\n{'='*70}")
        print(f"✅ Done!")
        print(f"   Requested : {len(filenames)} file(s)")
        print(f"   Indexed   : {total_pdfs_indexed} file(s)")
        print(f"   Skipped   : {len(skipped)} (already in ChromaDB)")
        print(f"   Failed    : {len(failed)}")
        print(f"   Chunks stored this run: {total_chunks_stored}")
        if skipped:
            print(f"\n⏭️  Skipped files: {skipped}")
        if failed:
            print(f"\n❌ Failed files : {failed}")
        print(f"{'='*70}")

        return {
            "indexed": total_pdfs_indexed,
            "skipped": skipped,
            "failed": failed,
            "total_chunks": total_chunks_stored,
            "status": "success"
        }

    def delete_file(self, filename: str):
        """
        Delete a file's embeddings from both ChromaDB collections.
        Use this before re-indexing an updated file.

        Args:
            filename: Exact filename as stored in ChromaDB (e.g. "Policy.pdf")
        """
        print(f"🗑️  Deleting '{filename}' from ChromaDB...")
        try:
            self.chunk_collection.delete(where={"filename": filename})
            self.pdf_collection.delete(where={"filename": filename})
            print(f"   ✅ Deleted successfully.")
        except Exception as e:
            print(f"   ❌ Error deleting: {e}")

    def index_pdfs(self):
        """
        Process all PDFs and store in ChromaDB with:
        1. Chunks for semantic search
        2. Full PDF summaries for context passing to LLM

        - Skips PDFs that are already indexed (resume-safe).
        - Inserts each PDF's data immediately after processing (no batch at end).
        - Sanitizes all metadata to avoid None/ChromaDB TypeError.
        """
        pdf_files = list(self.pdf_folder.glob("*.pdf"))
        print(f"📚 Found {len(pdf_files)} PDF files")

        # Track statistics
        category_stats = {'location': 0, 'division': 0, 'general': 0}
        identifier_stats = {}
        doc_type_stats = {}
        operations_count = 0
        total_chunks_stored = 0
        total_pdfs_indexed = 0
        skipped_count = 0

        for idx, pdf_path in enumerate(pdf_files):
            print(f"\n📄 Processing {idx+1}/{len(pdf_files)}: {pdf_path.name}")

            # ── SKIP if already indexed ──────────────────────────────────────
            if self.is_pdf_already_indexed(pdf_path.name):
                print(f"   ⏭️  Already indexed, skipping.")
                skipped_count += 1
                continue

            try:
                # Extract content
                pdf_content = self.extract_pdf_content(pdf_path)

                # Create chunks for semantic search
                chunks = self.chunk_content(pdf_content)
                print(f"   ✂️  Created {len(chunks)} chunks")

                # Create full PDF summary for context passing
                pdf_summary = self.create_pdf_summary(pdf_content)
                print(f"   📋 Full PDF summary created")

                if chunks:
                    category = chunks[0].get('category')
                    identifier = chunks[0].get('identifier')
                    doc_type = chunks[0].get('doc_type')

                    category_stats[category] = category_stats.get(category, 0) + 1
                    identifier_stats[identifier] = identifier_stats.get(identifier, 0) + 1
                    doc_type_stats[doc_type] = doc_type_stats.get(doc_type, 0) + 1

                    if chunks[0].get('is_operations'):
                        operations_count += 1

                    print(f"   🏷️  Category: {category.upper()}")
                    print(f"   📍 Identifier: {identifier}")
                    print(f"   📄 Document Type: {doc_type}")

                # ── Build chunk lists ────────────────────────────────────────
                chunk_documents = []
                chunk_embeddings = []
                chunk_metadatas = []
                chunk_ids = []

                for chunk_idx, chunk in enumerate(chunks):
                    embedding = self.generate_embedding(chunk["text"])

                    chunk_id = hashlib.md5(
                        f"{chunk['filename']}-{chunk['page']}-{chunk_idx}".encode()
                    ).hexdigest()

                    chunk_documents.append(chunk["text"])
                    chunk_embeddings.append(embedding)
                    chunk_metadatas.append(self.sanitize_metadata({
                        "filename": chunk["filename"],
                        "page": chunk["page"],
                        "type": chunk["type"],
                        "has_images": chunk["has_images"],
                        "has_tables": chunk["has_tables"],
                        "category": chunk["category"],
                        "identifier": chunk["identifier"],
                        "doc_type": chunk["doc_type"],
                        "is_operations": chunk["is_operations"],
                        "location": chunk.get("location"),
                        "division": chunk.get("division"),
                        "source_file": chunk["source_file"]
                    }))
                    chunk_ids.append(chunk_id)

                # ── Insert chunks immediately (per PDF) ──────────────────────
                batch_size = 100
                print(f"   💾 Storing {len(chunk_documents)} chunks in ChromaDB...")
                for i in range(0, len(chunk_documents), batch_size):
                    self.chunk_collection.add(
                        documents=chunk_documents[i:i+batch_size],
                        embeddings=chunk_embeddings[i:i+batch_size],
                        metadatas=chunk_metadatas[i:i+batch_size],
                        ids=chunk_ids[i:i+batch_size]
                    )
                total_chunks_stored += len(chunk_documents)

                # ── Build and insert full PDF summary immediately ─────────────
                pdf_id = hashlib.md5(
                    f"{pdf_summary['filename']}-full".encode()
                ).hexdigest()

                pdf_embedding = self.generate_embedding(pdf_summary["full_text"][:5000])

                self.pdf_collection.add(
                    documents=[pdf_summary["full_text"]],
                    embeddings=[pdf_embedding],
                    metadatas=[self.sanitize_metadata({
                        "filename": pdf_summary["filename"],
                        "location": pdf_summary.get("location"),
                        "division": pdf_summary.get("division"),
                        "document_type": pdf_summary["document_type"],
                        "category": pdf_summary["category"],
                        "identifier": pdf_summary["identifier"],
                        "is_operations": pdf_summary["is_operations"],
                        "total_pages": pdf_summary["total_pages"],
                        "total_images": pdf_summary["total_images"],
                        "total_tables": pdf_summary["total_tables"],
                        "has_mixed_content": pdf_summary["has_mixed_content"],
                        "page_summaries": json.dumps(pdf_summary["page_summaries"])
                    })],
                    ids=[pdf_id]
                )
                total_pdfs_indexed += 1

                print(f"   ✅ Indexed successfully")

            except Exception as e:
                print(f"   ❌ Error: {str(e)}")
                import traceback
                traceback.print_exc()
                continue

        print(f"\n{'='*70}")
        print(f"✅ Indexing complete!")
        print(f"\n📊 Statistics:")
        print(f"   Total PDFs found: {len(pdf_files)}")
        print(f"   Skipped (already indexed): {skipped_count}")
        print(f"   Newly indexed: {total_pdfs_indexed}")
        print(f"   Total chunks stored this run: {total_chunks_stored}")
        print(f"   Operations documents: {operations_count}")
        print(f"\n📁 Document Categories:")
        print(f"   Location-specific: {category_stats.get('location', 0)} documents")
        print(f"   Division-specific: {category_stats.get('division', 0)} documents")
        print(f"   General documents: {category_stats.get('general', 0)} documents")
        print(f"\n📄 Document Types:")
        for doc_type, count in sorted(doc_type_stats.items()):
            print(f"   {doc_type}: {count} document(s)")
        print(f"\n🏷️  Identifier Breakdown:")
        for identifier, count in sorted(identifier_stats.items()):
            print(f"   {identifier}: {count} document(s)")
        print(f"{'='*70}")

        return {
            "total_pdfs": len(pdf_files),
            "total_chunks": total_chunks_stored,
            "total_pdfs_indexed": total_pdfs_indexed,
            "skipped": skipped_count,
            "operations_docs": operations_count,
            "category_stats": category_stats,
            "doc_type_stats": doc_type_stats,
            "identifier_stats": identifier_stats,
            "status": "success"
        }

if __name__ == "__main__":
    processor = PDFProcessor(
        pdf_folder_path="./All_files",
        chroma_db_path="./chroma_db_new_3"
    )

    # ──────────────────────────────────────────────────────────────────────
    # OPTION A — Index only specific NEW files (use this for 2 new files)
    # Just add the exact filenames of the new files you added to ./All_files
    # ──────────────────────────────────────────────────────────────────────
    processor.index_specific_files(
        [
            "GHSE OP02 Incident Management Standard_1.0 (1).pdf","GHSE OP03 Miniumum HSE Requirements for Construction.pdf"
        ]
    )

    # ──────────────────────────────────────────────────────────────────────
    # OPTION B — Index entire folder (skips already-indexed files automatically)
    # Uncomment below if you want to scan the full folder instead
    # ──────────────────────────────────────────────────────────────────────
    # result = processor.index_pdfs()

    # ──────────────────────────────────────────────────────────────────────
    # OPTION C — Force re-index a file (delete old + re-embed fresh copy)
    # Use this if a file was updated/replaced in the folder
    # ──────────────────────────────────────────────────────────────────────
    # processor.delete_file("Policy Handbook 2026-27.pdf")
    # processor.index_specific_files(["Employment Separation Process.pdf"])