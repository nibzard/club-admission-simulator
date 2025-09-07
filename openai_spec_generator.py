#!/usr/bin/env python3
"""
OpenAI JSON Schema Generator

Generates OpenAI function calling JSON specifications from Python functions and classes.
Supports automatic type inference from docstrings and type hints.
"""

import ast
import inspect
import json
import re
from typing import Any, Dict, List, Optional, Union, get_type_hints
from pathlib import Path
import docstring_parser


class OpenAISpecGenerator:
    """Generate OpenAI function calling JSON specs from Python code."""
    
    def __init__(self):
        self.type_mapping = {
            'str': 'string',
            'int': 'integer', 
            'float': 'number',
            'bool': 'boolean',
            'list': 'array',
            'dict': 'object',
            'List': 'array',
            'Dict': 'object',
            'Optional': None,  # Handle specially
            'Union': None,     # Handle specially
        }
    
    def python_type_to_json_schema(self, python_type: str) -> Dict[str, Any]:
        """Convert Python type annotation to JSON schema type."""
        # Handle Optional[Type] -> Type with required: false
        if python_type.startswith('Optional['):
            inner_type = python_type[9:-1]  # Remove Optional[ and ]
            schema = self.python_type_to_json_schema(inner_type)
            return schema
            
        # Handle Union types
        if python_type.startswith('Union['):
            # For now, just take the first non-None type
            types = python_type[6:-1].split(', ')
            for t in types:
                if t.strip() != 'NoneType':
                    return self.python_type_to_json_schema(t.strip())
        
        # Handle generic types like List[str], Dict[str, int]
        if '[' in python_type:
            base_type = python_type.split('[')[0]
            if base_type in ['List', 'list']:
                return {"type": "array"}
            elif base_type in ['Dict', 'dict']:
                return {"type": "object"}
        
        # Basic type mapping
        json_type = self.type_mapping.get(python_type, 'string')
        return {"type": json_type} if json_type else {"type": "string"}
    
    def extract_function_info(self, func) -> Dict[str, Any]:
        """Extract function information for OpenAI spec."""
        try:
            # Get function signature
            sig = inspect.signature(func)
            
            # Parse docstring
            docstring = inspect.getdoc(func) or ""
            parsed_doc = docstring_parser.parse(docstring)
            
            # Build parameters schema
            parameters = {
                "type": "object",
                "properties": {},
                "required": []
            }
            
            # Get type hints
            try:
                type_hints = get_type_hints(func)
            except:
                type_hints = {}
            
            for param_name, param in sig.parameters.items():
                # Skip 'self' parameter
                if param_name == 'self':
                    continue
                
                # Get type information
                param_type = "string"  # default
                if param_name in type_hints:
                    type_str = str(type_hints[param_name])
                    # Clean up type string
                    type_str = type_str.replace("<class '", "").replace("'>", "")
                    type_str = type_str.replace("typing.", "")
                    param_schema = self.python_type_to_json_schema(type_str)
                else:
                    param_schema = {"type": "string"}
                
                # Get description from docstring
                param_desc = ""
                for doc_param in parsed_doc.params:
                    if doc_param.arg_name == param_name:
                        param_desc = doc_param.description or ""
                        break
                
                if param_desc:
                    param_schema["description"] = param_desc
                
                parameters["properties"][param_name] = param_schema
                
                # Check if parameter is required (no default value)
                if param.default == inspect.Parameter.empty:
                    parameters["required"].append(param_name)
            
            # Build function spec
            spec = {
                "name": func.__name__,
                "description": parsed_doc.short_description or func.__name__,
                "parameters": parameters
            }
            
            if parsed_doc.long_description:
                spec["description"] += f"\n\n{parsed_doc.long_description}"
            
            return spec
            
        except Exception as e:
            print(f"Error processing function {func.__name__}: {e}")
            return {
                "name": func.__name__,
                "description": func.__name__,
                "parameters": {"type": "object", "properties": {}, "required": []}
            }
    
    def generate_from_class(self, cls) -> List[Dict[str, Any]]:
        """Generate OpenAI specs for all public methods in a class."""
        specs = []
        
        for name, method in inspect.getmembers(cls, predicate=inspect.isfunction):
            # Skip private methods
            if name.startswith('_'):
                continue
                
            spec = self.extract_function_info(method)
            # Prefix class name to avoid naming conflicts
            spec["name"] = f"{cls.__name__}_{spec['name']}"
            specs.append(spec)
            
        return specs
    
    def generate_from_module(self, module_path: str) -> List[Dict[str, Any]]:
        """Generate OpenAI specs from all functions in a Python module."""
        specs = []
        
        # Import module dynamically
        spec = importlib.util.spec_from_file_location("module", module_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        
        # Extract functions
        for name, obj in inspect.getmembers(module):
            if inspect.isfunction(obj):
                if not name.startswith('_'):  # Skip private functions
                    specs.append(self.extract_function_info(obj))
            elif inspect.isclass(obj):
                if not name.startswith('_'):  # Skip private classes
                    specs.extend(self.generate_from_class(obj))
        
        return specs
    
    def generate_from_functions(self, functions: List) -> List[Dict[str, Any]]:
        """Generate OpenAI specs from a list of function objects."""
        specs = []
        for func in functions:
            specs.append(self.extract_function_info(func))
        return specs
    
    def save_specs(self, specs: List[Dict[str, Any]], output_path: str):
        """Save specs to JSON file."""
        with open(output_path, 'w') as f:
            json.dump(specs, f, indent=2)
        print(f"Saved {len(specs)} function specs to {output_path}")


def example_function(name: str, age: int, active: bool = True, tags: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Process user information and return formatted data.
    
    This function takes user details and formats them into a standardized
    dictionary structure for further processing.
    
    Args:
        name: The user's full name
        age: The user's age in years
        active: Whether the user account is active
        tags: Optional list of user tags or categories
        
    Returns:
        Formatted user information dictionary
    """
    return {
        "name": name,
        "age": age, 
        "active": active,
        "tags": tags or []
    }


class UserManager:
    """Manages user operations."""
    
    def create_user(self, username: str, email: str, role: str = "user") -> str:
        """
        Create a new user account.
        
        Args:
            username: Unique username for the account
            email: User's email address
            role: User role (user, admin, moderator)
            
        Returns:
            User ID of created account
        """
        return f"user_{username}"
    
    def update_user(self, user_id: str, **kwargs) -> bool:
        """
        Update user information.
        
        Args:
            user_id: ID of user to update
            **kwargs: Fields to update
            
        Returns:
            True if update successful
        """
        return True


if __name__ == "__main__":
    import importlib.util
    
    # Initialize generator
    generator = OpenAISpecGenerator()
    
    # Example 1: Generate spec for individual functions
    print("=== Example 1: Individual Function ===")
    func_specs = generator.generate_from_functions([example_function])
    print(json.dumps(func_specs[0], indent=2))
    
    print("\n=== Example 2: Class Methods ===")
    class_specs = generator.generate_from_class(UserManager)
    for spec in class_specs:
        print(json.dumps(spec, indent=2))
        print()
    
    # Example 3: Save all specs
    all_specs = func_specs + class_specs
    generator.save_specs(all_specs, "openai_function_specs.json")
    
    print(f"\n=== Generated {len(all_specs)} OpenAI function specifications ===")